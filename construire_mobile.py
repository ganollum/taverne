# -*- coding: utf-8 -*-
"""
construire_mobile.py : fabrique mobile.html (Taverne des Héros, version mobile)
à partir du fichier du jeu de stream, sans jamais modifier ce dernier.

Utilisation :
    python construire_mobile.py jeux-des-viewers-beta-1.70.9.html mobile.html 1.71
    (ajoute --clair à la fin pour une version lisible, non compactée, pour tester)

Ce que fait le script :
  - retire taverne-cle.js (aucune clé dans la version mobile, elle est publique) ;
  - remplace le tchat Twitch par un faux tchat local (les commandes du stream ne
    pilotent jamais les parties mobiles ; les boutons tactiles et les bots y écrivent) ;
  - range les sauvegardes du mobile à part (préfixe « taverneMobile: ») pour ne
    jamais toucher celles du stream, même dans le même navigateur ;
  - ajoute la connexion Google et la sauvegarde en ligne (Firebase / Firestore) ;
  - met le numéro de version mobile ;
  - compacte le code (sans commentaires, noms raccourcis) avec esbuild.
"""
import re
import sys

FIREBASE_CONFIG = """{
  apiKey: "AIzaSyDG6PYy0AdF2IShVVyfc3E8fiTHRb71S2M",
  authDomain: "taverne-des-heros-e014c.firebaseapp.com",
  projectId: "taverne-des-heros-e014c",
  storageBucket: "taverne-des-heros-e014c.firebasestorage.app",
  messagingSenderId: "503967098588",
  appId: "1:503967098588:web:00b527d3ab20427a1b7619"
}"""
SDK = "https://www.gstatic.com/firebasejs/10.14.1"

# Clés du jeu sauvegardées en ligne. Tout le reste (jeton Twitch, réglages du
# stream, copies de secours...) reste sur le téléphone et n'est jamais envoyé.
# Même règle que la sauvegarde du jeu (CLES_SAUVEGARDE), sans la copie de secours.
CLES_SYNCHRO = r"^(?!battleProfilsAvantReset$)(battle.+|bossVictoires|bataille_victoires.*|taverneSaison.*|taverneExploits|taverne-calinette-file)$"

# ---------------------------------------------------------------------------
# 1) Petit script injecté en tout premier, dans la page ET dans chacun des trois
#    jeux (iframes) : rangement à part des sauvegardes + tchat Twitch coupé.
# ---------------------------------------------------------------------------
PATCH = r"""(function () {
  if (window.__taverneMobile) return; window.__taverneMobile = true;
  var haut = window; try { if (window.top && window.top.document) haut = window.top; } catch (e) {}
  var P = 'taverneMobile:';
  var S = Storage.prototype, g = S.getItem, s = S.setItem, r = S.removeItem, k = S.key, c = S.clear;
  var nb = Object.getOwnPropertyDescriptor(S, 'length').get;
  var L = null; try { L = window.localStorage; } catch (e) {}
  if (L) {
    var a_moi = function (t) { return t === L; };
    var cles = function (t) { var a = [], n = nb.call(t); for (var i = 0; i < n; i++) { var x = k.call(t, i); if (x && x.indexOf(P) === 0) a.push(x.slice(P.length)); } return a; };
    S.getItem = function (x) { return a_moi(this) ? g.call(this, P + x) : g.call(this, x); };
    S.setItem = function (x, v) { return a_moi(this) ? s.call(this, P + x, v) : s.call(this, x, v); };
    S.removeItem = function (x) { return a_moi(this) ? r.call(this, P + x) : r.call(this, x); };
    S.key = function (i) { if (!a_moi(this)) return k.call(this, i); var a = cles(this); return i < a.length ? a[i] : null; };
    S.clear = function () { if (!a_moi(this)) return c.call(this); var t = this; cles(t).forEach(function (x) { r.call(t, P + x); }); };
    Object.defineProperty(S, 'length', { configurable: true, get: function () { return a_moi(this) ? cles(this).length : nb.call(this); } });
    window.__taverneBrut = { get: function (x) { return g.call(L, P + x); }, set: function (x, v) { s.call(L, P + x, v); },
      suppr: function (x) { r.call(L, P + x); }, cles: function () { return cles(L); }, prefixe: P };
  }
  // 🔋 Économie de batterie : un jeu caché (cadre masqué) ne se redessine plus.
  // (Limite à 30 images/s seulement si l'adresse contient ?ips=30 : toutes les boucles d'une même
  //  image sont gardées ou sautées ENSEMBLE, sinon l'une efface et l'autre ne redessine pas = clignotement.)
  var rAF = window.requestAnimationFrame && window.requestAnimationFrame.bind(window);
  var adr = ''; try { adr = (window.top || window).location.search; } catch (e) {}
  var limite30 = /[?&]ips=30/.test(adr);
  if (rAF) {
    var cache = function () { try { var fe = window.frameElement; return !!fe && fe.style.display === 'none'; } catch (e) { return false; } };
    var tGarde = -1, creneau = -1;
    var garder = function (t) {
      if (!limite30 || t === tGarde) return true;          // même image qu'une boucle déjà gardée : on garde aussi
      var c = Math.floor(t / 33.3);
      if (c !== creneau) { creneau = c; tGarde = t; return true; }
      return false;
    };
    window.requestAnimationFrame = function (cb) {
      return rAF(function boucle(t) {
        if (cache()) {
          // jeu caché : son moteur de son se met en pause s'il n'a rien joué depuis 5 s (il reprend dès qu'un son est joué)
          (window.__tmSons || []).forEach(function (a) {
            if (a.state === 'running' && performance.now() - (a.__tmJoue || 0) > 5000) a.suspend().catch(function () {});
          });
          setTimeout(function () { rAF(boucle); }, 300); return;
        }
        if (!garder(t)) { rAF(boucle); return; }
        if (window.__tmNouvelleImage) window.__tmNouvelleImage(t);
        cb(t);
      });
    };
  }

  // 👆 TACTILE dans l'Arène et le Donjon : on « écoute » le dessin du jeu pour savoir, à chaque image,
  // où sont les éléments touchables (classes, spés, !ok, sorts, vote d'instance, héroïque) et quelle
  // commande ils envoient. Rien n'est ajouté à l'écran : ce sont les dessins du jeu qui deviennent touchables.
  if (window !== haut) window.addEventListener('load', function () {
    var G = function (n) { try { return (0, eval)(n); } catch (e) { return undefined; } };
    var lecteur = function (n) { try { return (0, eval)('(function(){ try { return ' + n + '; } catch (e) { return undefined; } })'); } catch (e) { return function () {}; } };
    var lireS = lecteur('S'), lireCtx = lecteur('ctx'), lireRegles = lecteur('REGLES');
    var remplacer = function (n, f) { var o = G(n); if (typeof o !== 'function') return; window.__tmFn = f(o); try { (0, eval)(n + ' = window.__tmFn'); } catch (e) {} };
    var zones = [], dernierT = -1, rr = null, ligne = null, rangee = null, rangeeY = 0;
    window.__tmZones = [];
    var ctxVisible = function () { var c = lireCtx(); return c && c.canvas && c.canvas.isConnected ? c : null; };
    var zone = function (x, y, w, h, cmd) {
      var c = ctxVisible(); if (!c) return;
      var m = c.getTransform(), x1 = m.a * x + m.c * y + m.e, y1 = m.b * x + m.d * y + m.f;
      var x2 = m.a * (x + w) + m.c * (y + h) + m.e, y2 = m.b * (x + w) + m.d * (y + h) + m.f;
      zones.push({ x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1), cmd: cmd });
    };
    window.__tmNouvelleImage = function (t) { if (t !== dernierT) { dernierT = t; if (zones.length) window.__tmZones = zones; zones = []; rangee = null; } };   // image sans dessin : on garde les zones précédentes
    var moi = function () { try { return haut.TM && haut.TM.login; } catch (e) { return null; } };
    var joueurs = function () { var S = lireS(); return S ? [].concat(S.joueurs || [], S.inscrits || []) : []; };
    remplacer('rrect', function (o) { return function (x, y, w, h, r) { rr = [x, y, w, h]; return o.apply(this, arguments); }; });
    remplacer('ligneUI', function (o) { return function (x, y, w, h) { ligne = [x, y, w, h]; return o.apply(this, arguments); }; });
    remplacer('toucheUI', function (o) { return function (x, yc, txt) {
      if (/^!([1-9]|1[0-2])$/.test(txt) && ligne) zone(ligne[0], ligne[1], ligne[2], ligne[3], txt);   // une ligne de sort
      return o.apply(this, arguments); }; });
    remplacer('texte', function (o) { return function (str, x, y) {
      var r = o.apply(this, arguments);
      if (typeof str !== 'string') return r;
      if (str.length > 60) {                                                   // seul texte long utile : le bandeau héroïque
        if (str.indexOf('⚔ MODE HÉROÏQUE') === 0 && rr) { var SH = lireS(); if (SH && SH.vote) zone(rr[0], rr[1], rr[2], rr[3], '!hero'); }
        return r;
      }
      var js = joueurs(), j = null;
      for (var i = 0; i < js.length; i++) if (js[i] && js[i].nom === str) { j = js[i]; break; }
      if (j) { rangee = j.login === moi() ? j : null; rangeeY = y; }                            // la rangée du panneau qui est la mienne
      else if (rangee && rr && rangee.classe) {                                // bouton de spé de MA rangée
        var R = lireRegles(), specs = R && R.CLASSES[rangee.classe] ? R.CLASSES[rangee.classe].specs : [];
        var proche = rr[1] >= rangeeY - 25 && rr[1] <= rangeeY + 70;            // juste sous MON pseudo
        for (var k = 0; proche && k < specs.length; k++) if (specs[k].nom === str) { zone(rr[0], rr[1], rr[2], rr[3], '!spe ' + (k + 1)); break; }
        if (str === '⏳ !ok') { var c = ctxVisible(); var w = c ? c.measureText(str).width : 60; zone(x - w - 30, y - 20, w + 60, 40, '!ok'); }
      }
      if (str === '!ok' && rr) zone(rr[0], rr[1], rr[2], rr[3], '!ok');
      var np = { 'DOS (boss)': 1, 'DANS LE DOS': 1, 'AVANT': 2, 'ARRIÈRE': 3 }[str];      // cases du panneau « placement »
      if (np && ligne && ligne[3] === 56 && Math.abs(x - (ligne[0] + 32)) < 3) zone(ligne[0], ligne[1], ligne[2], ligne[3], '!pos ' + np);        // la case « !ok » de « Comment choisir ? »
      var v = /^!vote ([1-5])$/.exec(str);
      var SV = lireS();
      if (v && SV && SV.vote) zone(x - 128, 222, 256, 660, str);                                // une carte d'instance (Donjon)
      if (str.indexOf('⚔ MODE HÉROÏQUE') === 0 && rr && SV && SV.vote) zone(rr[0], rr[1], rr[2], rr[3], '!hero');
      return r; }; });
    // ⚡ La galerie des 10 classes (Donjon/Arène) : dessinée dans une image cachée, puis recopiée à chaque
    // image (sur téléphone elle coûtait ~60 ms par image dans le Donjon).
    remplacer('dessinerGrilleClasses', function (o) {
      var off = null, cle = '', derniere = 0, enCours = false, M = 60, cout = 20;
      window.__tmGalerie = { vraies: 0, total: 0 };
      return function (x0, y0, W, H) {
        var reel = lireCtx();
        if (enCours || !reel || typeof W !== 'number' || !reel.canvas || !reel.canvas.isConnected) return o.apply(this, arguments);
        // galerie FIGÉE (choix de Julien) : toujours le même instant (pose stable), redessinée quand
        // un choix change (classes prises, compteurs), plus 2 fois au tout début (le temps que tout soit chargé)
        var args = Array.prototype.slice.call(arguments);
        if (typeof args[4] === 'number') args[4] = 1000;
        var SG = lireS(), etat = SG ? [].concat(SG.joueurs || [], SG.inscrits || []).map(function (p) { return p && (p.login + ':' + p.classe); }).join('|') : '';
        var k = [x0, y0, W, H].join(',') + etat + JSON.stringify(args.slice(4).filter(function (a) { return typeof a !== 'number'; }));
        var now = performance.now(), w = Math.ceil(W + 2 * M), h = Math.ceil(H + 2 * M);
        if (!off) off = document.createElement('canvas');
        window.__tmGalerie.total++;
        if (k !== cle || (now - derniere > 1500 && window.__tmGalerie.vraies < 3)) {   // + 2 essais au début (images pas encore chargées)
          window.__tmGalerie.vraies++; var debut = performance.now();
          if (off.width !== w || off.height !== h) { off.width = w; off.height = h; }
          var oc = off.getContext('2d');
          oc.setTransform(1, 0, 0, 1, 0, 0); oc.clearRect(0, 0, w, h); oc.translate(M - x0, M - y0);
          enCours = true; window.__tmCtxTmp = oc;
          try { (0, eval)('ctx = window.__tmCtxTmp'); o.apply(this, args); }
          finally { window.__tmCtxTmp = reel; (0, eval)('ctx = window.__tmCtxTmp'); enCours = false; }
          cle = k; derniere = performance.now(); cout = cout * 0.7 + (derniere - debut) * 0.3;
        }
        reel.drawImage(off, x0 - M, y0 - M);
      };
    });
    // Donjon : les positions (!pos 1 dos, 2 avant, 3 arrière) — plaques au sol et cases du panneau
    remplacer('dessinerPlaquePos', function (o) { return function (n, x, y) {
      var r = o.apply(this, arguments);
      if (n >= 1 && n <= 3 && typeof x === 'number') zone(x - 130, y - 22, 260, 44, '!pos ' + n);
      return r; }; });
    var cartes = function (o, grille) { return function (x0, y0, W, H) {
      var r = o.apply(this, arguments);
      var R = lireRegles(); if (!R) return r;
      var n = R.ORDRE.length;
      if (grille || (arguments[6] !== true && H >= 360)) {
        var cw = W / 5, top = y0 + 44, ch = (H - 44) / 2;
        for (var i = 0; i < n; i++) zone(x0 + (i % 5) * cw + 5, top + Math.floor(i / 5) * ch + 4, cw - 10, ch - 8, '!classe ' + (i + 1));
      } else {
        var cw2 = W / n;
        for (var k = 0; k < n; k++) zone(x0 + cw2 * k + 5, y0 + 34, cw2 - 10, H - 34, '!classe ' + (k + 1));
      }
      return r; }; };
    remplacer('dessinerGrilleClasses', function (o) { return cartes(o, true); });
    remplacer('dessinerGalerieClasses', function (o) { return function (x0, y0, W, H, cmd, compact) {
      if (!compact && H >= 360) return o.apply(this, arguments);   // passe par dessinerGrilleClasses
      return cartes(o, false).apply(this, arguments); }; });
  });
  // 🧪 Tests de fluidité (adresse) : ?leger=1 = le mode « ordinateur à la peine » du jeu dès le départ
  // (contour et lumière des personnages coupés) ; ?leger=2 = en plus, aucune ombre floue (shadowBlur).
  var leger = (/[?&]leger=([12])/.exec(adr) || [])[1];
  if (leger) {
    if (window !== haut) window.addEventListener('load', function () {
      try { var Q = (0, eval)('QUALITE'); if (Q) { Q.contour = false; Q.lumiere = false; } } catch (e) {}
    });
    if (leger === '2' && window.CanvasRenderingContext2D) {
      var dsb = Object.getOwnPropertyDescriptor(CanvasRenderingContext2D.prototype, 'shadowBlur');
      Object.defineProperty(CanvasRenderingContext2D.prototype, 'shadowBlur', { configurable: true,
        get: function () { return dsb.get.call(this); }, set: function () { dsb.set.call(this, 0); } });
    }
  }
  // 🐞 Une erreur JavaScript (page ou jeu) s'écrit en rouge en bas de l'écran : utile pour les tests sur téléphone.
  var noterErreur = function (txt) {
    try {
      var d = haut.document, b = d.getElementById('tm-erreurs');
      if (!b) { b = d.createElement('div'); b.id = 'tm-erreurs';
        b.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:100002;max-height:30vh;overflow:auto;padding:4px 8px;background:rgba(120,0,0,.85);color:#fff;font:12px monospace;white-space:pre-wrap';
        d.documentElement.appendChild(b); }
      var h = new Date(), hh = h.toTimeString().slice(0, 8);
      b.appendChild(d.createTextNode(hh + ' ' + (window === haut ? 'page' : 'jeu') + ' : ' + txt + '\n'));
      while (b.childNodes.length > 6) b.removeChild(b.firstChild);   // on garde les 6 DERNIERS messages
    } catch (e) {}
  };
  window.addEventListener('error', function (e) { noterErreur((e.message || 'erreur') + ' (ligne ' + (e.lineno || '?') + ')'); });
  window.addEventListener('unhandledrejection', function (e) { noterErreur('promesse : ' + String(e.reason && e.reason.message || e.reason)); });
  // 🔊 Son sans crépitement : sur téléphone, une réserve de son plus grande (latencyHint « playback »).
  ['AudioContext', 'webkitAudioContext'].forEach(function (nom) {
    var A = window[nom]; if (!A) return;
    var B = function (o) {
      var a = new A(Object.assign({ latencyHint: 'playback' }, o || {}));
      (window.__tmSons = window.__tmSons || []).push(a);
      // on note quand ce moteur joue un son (la Bataille joue aussi avec celui du Donjon)
      a.__tmJoue = performance.now();
      ['createOscillator', 'createBufferSource'].forEach(function (m) {
        var o = a[m]; if (o) a[m] = function () { a.__tmJoue = performance.now(); return o.apply(a, arguments); };
      });
      // limiteur : tous les sons passent par lui avant le haut-parleur (plus de saturation qui crépite)
      try {
        var lim = a.createDynamicsCompressor();
        lim.threshold.value = -10; lim.knee.value = 6; lim.ratio.value = 12; lim.attack.value = 0.003; lim.release.value = 0.2;
        var vol = a.createGain(); vol.gain.value = 0.4;   // le limiteur de Chrome remonte le volume : on compense
        lim.connect(vol); vol.connect(a.destination);
        Object.defineProperty(a, 'destination', { configurable: true, get: function () { return lim; } });
      } catch (e) {}
      return a;
    };
    B.prototype = A.prototype; window[nom] = B;
  });
  // 🚀 Images relues (getImageData) : Chrome sur téléphone les sort de la puce graphique, et les recopier
  // à l'écran à chaque image coûte très cher (Donjon à 8 images/s). On en garde une COPIE NEUVE, qui reste
  // dans la puce graphique, refaite seulement si l'image d'origine change. (?gpu=0 pour comparer sans.)
  if (!/[?&]gpu=0/.test(adr) && !/[?&]cpu=2/.test(adr) && !(window.__tmJeu === 'donjon' && L && g.call(L, P + '__donjonCpu') === '1' && !/[?&]cpu=0/.test(adr)) && window.CanvasRenderingContext2D) (function () {
    var P = CanvasRenderingContext2D.prototype, lire = P.getImageData, dessiner = P.drawImage;
    var change = function (c) { if (c && c.__lu) c.__gen = (c.__gen || 0) + 1; };
    var copies = [];
    P.getImageData = function () { var c = this.canvas; if (c) { c.__lu = true; c.__gen = (c.__gen || 0) + 1; } return lire.apply(this, arguments); };
    ['fillRect', 'clearRect', 'strokeRect', 'putImageData', 'fill', 'stroke', 'fillText', 'strokeText'].forEach(function (m) {
      var o = P[m]; if (!o) return;
      P[m] = function () { change(this.canvas); return o.apply(this, arguments); };
    });
    P.drawImage = function (src) {
      change(this.canvas);
      if (src && src.__lu && src !== this.canvas && src.width * src.height >= 400000 && src.getContext) {
        var k = src.__copie;
        if (!k || k.__genSrc !== src.__gen || k.width !== src.width || k.height !== src.height) {
          if (!k) {   // au plus 4 copies : la plus ancienne est libérée (mémoire graphique limitée sur téléphone)
            copies.push(src);
            if (copies.length > 4) { var vieux = copies.shift(); if (vieux.__copie) { vieux.__copie.width = 0; vieux.__copie = null; } }
          }
          k = src.__copie = document.createElement('canvas'); k.__tmCopie = true;
          k.width = src.width; k.height = src.height;
          dessiner.call(k.getContext('2d'), src, 0, 0);
          k.__genSrc = src.__gen;
        }
        var a = Array.prototype.slice.call(arguments); a[0] = k;
        return dessiner.apply(this, a);
      }
      return dessiner.apply(this, arguments);
    };
  })();
  // 🔬 ?mesure=2 : dans chaque jeu, on chronomètre les fonctions du jeu (temps inclusif par image).
  if (/[?&]mesure=2/.test(adr) && window !== haut) window.addEventListener('load', function () {
    var stats = {}, prof = 0, nImg = 0, dernierT = -1;
    var pics = [];
    window.__tmProf = { stats: stats, pics: pics, images: function () { return nImg; }, raz: function () { for (var k in stats) delete stats[k]; nImg = 0; } };
    var oR = window.requestAnimationFrame;
    window.requestAnimationFrame = function (cb) { return oR(function (t) { if (t !== dernierT) { dernierT = t; nImg++; } cb(t); }); };
    Object.getOwnPropertyNames(window).forEach(function (n) {
      var f; try { f = window[n]; } catch (e) { return; }
      if (typeof f !== 'function' || /^(__|webkit|on|requestAnimationFrame$)/.test(n) || /^[A-Z]/.test(n)) return;
      var src; try { src = Function.prototype.toString.call(f); } catch (e) { return; }
      if (src.indexOf('[native code]') >= 0) return;
      var enCours = 0;
      var w = function () {
        if (enCours) return f.apply(this, arguments);
        enCours = 1; var a = performance.now();
        try { return f.apply(this, arguments); }
        finally { enCours = 0; var d = performance.now() - a; var st = stats[n] || (stats[n] = [0, 0]); st[0] += d; st[1]++;
          if (d > 40 && !/^(image|dessinerImage|boucle)$/.test(n)) { pics.push(Math.round(d) + ' ms  ' + n); if (pics.length > 6) pics.shift(); } }
      };
      try { window[n] = w; } catch (e) {}
    });
  });
  window.__tmBilan = function () {
    var n = 0, px = 0, l = window.__tmToiles || [];
    for (var i = 0; i < l.length; i++) { var c = l[i].deref(); if (c && c.width && c.height) { n++; px += c.width * c.height; } }
    return { n: n, mo: Math.round(px * 4 / 1048576) };
  };
  // 🧯 Toile perdue (mémoire graphique pleine sur téléphone) : on l'écrit en rouge à l'écran.
  var enMemoireNormale = /[?&]cpu=1/.test(adr);
  // Le Donjon fait planter le pilote graphique de certains téléphones (toiles perdues, écran qui clignote) :
  // dès qu'une toile est perdue dans le Donjon, ce téléphone est mémorisé et le Donjon passe au processeur
  // (?cpu=0 pour forcer la puce graphique, ?cpu=2 pour forcer le processeur partout).
  var donjonCpuMemo = false; try { donjonCpuMemo = window.__tmJeu === 'donjon' && L && g.call(L, P + '__donjonCpu') === '1'; } catch (e) {}
  var toutProcesseur = /[?&]cpu=2/.test(adr) || (donjonCpuMemo && !/[?&]cpu=0/.test(adr) && !/[?&]cpu=g/.test(adr));   // ?cpu=2 : TOUTES les toiles (écran compris) dessinées par le processeur
  if (window.HTMLCanvasElement) {
    var gc = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (type, opts) {
      // ?cpu=1 : une toile HORS écran (image toute prête) est rangée en mémoire normale, pas graphique
      if (toutProcesseur && String(type) === '2d') {
        if (!this.__tmCompte) { this.__tmCompte = true; var c0 = this; (window.__tmToiles = window.__tmToiles || []).push(window.WeakRef ? new WeakRef(c0) : { deref: function () { return c0; } }); }
        return gc.call(this, type, Object.assign({}, opts || {}, { willReadFrequently: true }));
      }
      if (enMemoireNormale && String(type) === '2d' && !this.isConnected && !this.__tmCopie && !opts)
        return gc.call(this, type, { willReadFrequently: true });
      if (!this.__tmSurveille && String(type).indexOf('2d') === 0) {
        this.__tmSurveille = true; var c = this;
        (window.__tmToiles = window.__tmToiles || []).push(window.WeakRef ? new WeakRef(c) : { deref: function () { return c; } });
        c.addEventListener('contextlost', function () {
          noterErreur('toile perdue ' + c.width + '×' + c.height + (c.isConnected ? ' (ÉCRAN)' : ' (cache)'));
          // Donjon en puce graphique qui perd ses toiles (vieux pilotes, ex. Adreno 618) : on mémorise ce téléphone
          // et on relance le Donjon au processeur, une seule fois.
          if (window.__tmJeu === 'donjon' && !toutProcesseur && !/[?&]cpu=0/.test(adr) && !window.__tmBascule) {
            window.__tmBascule = true;
            try { s.call(L, P + '__donjonCpu', '1'); } catch (e) {}
            try { if (haut.__tmRelancerDonjon) setTimeout(function () { haut.__tmRelancerDonjon(); }, 50); } catch (e) {}
          }
        });
        c.addEventListener('contextrestored', function () { noterErreur('toile revenue ' + c.width + '×' + c.height); });
      }
      return gc.apply(this, arguments);
    };
  }
  // 🌫 ?flou=1 : les gros flous (blur ≥ 4 px) sont faits « à la manière des jeux vidéo » (image réduite
  // puis ré-agrandie) au lieu du filtre de Chrome, très lourd pour la puce graphique d'un téléphone.
  if (/[?&]flou=1/.test(adr) && window.CanvasRenderingContext2D) (function () {
    var P = CanvasRenderingContext2D.prototype, fd = Object.getOwnPropertyDescriptor(P, 'filter');
    var sv = P.save, rs = P.restore, di = P.drawImage, tmp = null;
    Object.defineProperty(P, 'filter', { configurable: true,
      get: function () { return this.__tmFiltre !== undefined ? this.__tmFiltre : fd.get.call(this); },
      set: function (v) {
        var m = /blur\(\s*([\d.]+)px\s*\)/.exec(String(v));
        if (m && +m[1] >= 4) { this.__tmFlou = +m[1]; this.__tmFiltre = v; fd.set.call(this, String(v).replace(/blur\([^)]*\)/, '').trim() || 'none'); }
        else { this.__tmFlou = 0; this.__tmFiltre = undefined; fd.set.call(this, v); }
      } });
    P.save = function () { (this.__tmPile = this.__tmPile || []).push([this.__tmFlou, this.__tmFiltre]); return sv.call(this); };
    P.restore = function () { var e = (this.__tmPile || []).pop(); if (e) { this.__tmFlou = e[0]; this.__tmFiltre = e[1]; } return rs.call(this); };
    P.drawImage = function (src) {
      var r = this.__tmFlou;
      if (!r || !src || !src.width) return di.apply(this, arguments);
      var a = arguments, sx = 0, sy = 0, sw = src.width, sh = src.height, dx, dy, dw, dh;
      if (a.length >= 9) { sx = a[1]; sy = a[2]; sw = a[3]; sh = a[4]; dx = a[5]; dy = a[6]; dw = a[7]; dh = a[8]; }
      else if (a.length >= 5) { dx = a[1]; dy = a[2]; dw = a[3]; dh = a[4]; }
      else { dx = a[1]; dy = a[2]; dw = sw; dh = sh; }
      var k = Math.max(2, r / 1.5), w = Math.max(1, Math.round(dw / k)), h = Math.max(1, Math.round(dh / k));
      tmp = tmp || document.createElement('canvas'); if (tmp.width < w) tmp.width = w; if (tmp.height < h) tmp.height = h;
      var t = tmp.getContext('2d'); t.clearRect(0, 0, w, h); t.imageSmoothingEnabled = true; t.imageSmoothingQuality = 'high';
      di.call(t, src, sx, sy, sw, sh, 0, 0, w, h);
      var ism = this.imageSmoothingEnabled; this.imageSmoothingEnabled = true;
      var res = di.call(this, tmp, 0, 0, w, h, dx, dy, dw, dh);
      this.imageSmoothingEnabled = ism; return res;
    };
  })();
  // 🔎 Diagnostic : ?filtre=0 coupe les filtres de couleur (ctx.filter), ?ombre=0 coupe les ombres floues.
  if (window.CanvasRenderingContext2D && (/[?&]filtre=0/.test(adr) || /[?&]ombre=0/.test(adr))) (function () {
    var P = CanvasRenderingContext2D.prototype;
    if (/[?&]filtre=0/.test(adr)) {
      var fd2 = Object.getOwnPropertyDescriptor(P, 'filter');
      Object.defineProperty(P, 'filter', { configurable: true, get: function () { return 'none'; }, set: function () { fd2.set.call(this, 'none'); } });
    }
    if (/[?&]ombre=0/.test(adr)) {
      var sd = Object.getOwnPropertyDescriptor(P, 'shadowBlur');
      Object.defineProperty(P, 'shadowBlur', { configurable: true, get: function () { return 0; }, set: function () { sd.set.call(this, 0); } });
    }
  })();
  // Pas d'avatar Twitch sur mobile : le pseudo d'un joueur mobile n'est pas son compte Twitch
  // (on afficherait la photo d'un inconnu). Le jeu garde son avatar par défaut.
  var F = window.fetch && window.fetch.bind(window);
  if (F) window.fetch = function (u, o) {
    if (String(u && u.url || u).indexOf('decapi.me') >= 0) return Promise.resolve(new Response(''));
    return F(u, o);
  };
  // Pas de vrai tchat Twitch dans la version mobile : un FAUX TCHAT LOCAL le remplace.
  // Les jeux s'y connectent comme à Twitch ; les boutons tactiles et les bots y écrivent
  // leurs commandes (window.top.__tmBus.dire), et chaque jeu les reçoit comme sur le stream.
  if (!haut.__tmBus) haut.__tmBus = { prises: [], dire: function (login, nom, msg, couleur) {
    var ligne = '@badges=;color=' + (couleur || '#8ab4f8') + ';display-name=' + nom + ' :' + login + '!' + login + '@' + login +
                '.tmi.twitch.tv PRIVMSG #ganollum :' + msg + '\r\n';
    this.prises.slice().forEach(function (s) { if (s.readyState === 1 && s.onmessage) { try { s.onmessage({ data: ligne }); } catch (e) { console.error(e); } } });
  } };
  var WS = window.WebSocket;
  window.WebSocket = function (u, p) {
    if (String(u).indexOf('twitch.tv') >= 0) {
      var s = { readyState: 0, url: u, send: function () {}, close: function () { s.readyState = 3; },
                addEventListener: function () {}, removeEventListener: function () {} };
      haut.__tmBus.prises.push(s);
      setTimeout(function () { s.readyState = 1; if (s.onopen) try { s.onopen({}); } catch (e) {} }, 30);
      return s;
    }
    return p === undefined ? new WS(u) : new WS(u, p);
  };
  window.WebSocket.CONNECTING = 0; window.WebSocket.OPEN = 1; window.WebSocket.CLOSING = 2; window.WebSocket.CLOSED = 3;
})();"""

# ---------------------------------------------------------------------------
# 2) Écran de connexion + sauvegarde en ligne (page principale seulement).
# ---------------------------------------------------------------------------
ECRAN = r"""
<style>
  /* Écran d'accueil « parchemin » (choix C) et bords brun sombre fondus (choix 3) */
  html { background: #1b1410; overflow: hidden; width: 100%; height: 100%; }
  /* Le jeu (1920 px) ne doit pas élargir la page du téléphone : il est « posé » en position fixe. */
  body.tm-jeu { position: fixed; left: 0; top: 0; margin: 0; }
  /* les touchers passent tous par la page (qui sait quoi toucher dans le jeu affiché) */
  body.tm-jeu iframe { pointer-events: none !important; }
  #tm-accueil { position: fixed; inset: 0; z-index: 99999; display: flex; align-items: center; justify-content: center;
    background: radial-gradient(ellipse at 50% 45%, #6b4a2e, #2b1b10 75%); font-family: Georgia, 'Times New Roman', serif; }
  #tm-parch { position: relative; box-sizing: border-box; width: min(82vw, 330px); padding: 44px 22px 52px; text-align: center;
    background: linear-gradient(#f4e4bf, #e6cf9c); border-radius: 6px; color: #3d2a14;
    box-shadow: 0 12px 28px rgba(0,0,0,.6), inset 0 0 30px rgba(150,100,40,.35); }
  #tm-parch::before, #tm-parch::after { content: ''; position: absolute; left: -12px; right: -12px; height: 24px; border-radius: 12px;
    background: linear-gradient(#cdb07a, #a7864c); box-shadow: 0 3px 6px rgba(0,0,0,.4); }
  #tm-parch::before { top: -12px; } #tm-parch::after { bottom: -12px; }
  #tm-parch h1 { margin: 0; font-size: 32px; line-height: 1.15; color: #6e1f12; font-weight: bold; }
  #tm-parch .tm-trait { margin: 12px auto; width: 130px; border-top: 2px solid #8b6a3a; }
  #tm-parch .tm-sous { font-size: 14px; letter-spacing: 1px; }
  #tm-google { margin-top: 24px; display: inline-flex; align-items: center; gap: 9px; padding: 12px 18px; white-space: nowrap;
    font: 16px Georgia, serif; border: 0; border-radius: 999px; background: #6e1f12; color: #f4e4bf; cursor: pointer;
    box-shadow: 0 3px 8px rgba(0,0,0,.35); }
  #tm-google:disabled { opacity: .55; cursor: default; }
  #tm-google .tm-g { width: 20px; height: 20px; border-radius: 50%; background: #fff; color: #4285f4; font: bold 14px Arial, sans-serif;
    display: inline-flex; align-items: center; justify-content: center; }
  #tm-msg { min-height: 20px; margin: 14px 0 0; font-size: 14px; color: #8e2b18; }
  #tm-sceau { position: absolute; right: 18px; bottom: -6px; z-index: 1; width: 54px; height: 54px; border-radius: 50%;
    background: radial-gradient(circle at 40% 35%, #d04a38, #8e1f14 70%); box-shadow: 0 3px 6px rgba(0,0,0,.5);
    color: #f3c9a5; font: bold 23px Georgia, serif; display: flex; align-items: center; justify-content: center; }
  body.tm-jeu::after { content: ''; position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; z-index: 9999; pointer-events: none;
    background: linear-gradient(90deg, #1b1410, rgba(27,20,16,0) 4%, rgba(27,20,16,0) 96%, #1b1410); }
  /* Message « Tourne ton téléphone » quand le jeu est tenu en hauteur */
  #tm-tourner { display: none; position: fixed; inset: 0; z-index: 100000; align-items: center; justify-content: center;
    background: radial-gradient(ellipse at 50% 45%, #6b4a2e, #2b1b10 75%); font-family: Georgia, 'Times New Roman', serif; }
  @media (orientation: portrait) { html.tm-actif #tm-tourner { display: flex; } }
  #tm-tourner .tm-carte { position: relative; box-sizing: border-box; width: min(78vw, 300px); padding: 34px 20px 30px; text-align: center;
    background: linear-gradient(#f4e4bf, #e6cf9c); border-radius: 6px; color: #3d2a14;
    box-shadow: 0 12px 28px rgba(0,0,0,.6), inset 0 0 30px rgba(150,100,40,.35); }
  #tm-tourner .tm-carte::before, #tm-tourner .tm-carte::after { content: ''; position: absolute; left: -12px; right: -12px; height: 22px;
    border-radius: 11px; background: linear-gradient(#cdb07a, #a7864c); box-shadow: 0 3px 6px rgba(0,0,0,.4); }
  #tm-tourner .tm-carte::before { top: -11px; } #tm-tourner .tm-carte::after { bottom: -11px; }
  #tm-tourner .tm-tel { width: 38px; height: 66px; margin: 6px auto 22px; border: 4px solid #6e1f12; border-radius: 8px;
    position: relative; animation: tm-pivot 2.4s ease-in-out infinite; }
  #tm-tourner .tm-tel::after { content: ''; position: absolute; left: 50%; bottom: 4px; width: 8px; height: 8px; margin-left: -4px;
    border-radius: 50%; background: #6e1f12; }
  @keyframes tm-pivot { 0%, 25% { transform: rotate(0deg); } 55%, 85% { transform: rotate(-90deg); } 100% { transform: rotate(0deg); } }
  #tm-tourner .tm-titre { font-size: 22px; font-weight: bold; color: #6e1f12; }
  #tm-tourner .tm-texte { margin-top: 8px; font-size: 14px; }
  #tm-version { position: fixed; bottom: 14px; left: 0; right: 0; text-align: center; font-size: 12px; color: #f4e4bf; opacity: .5; }
  #tm-compte { position: fixed; top: 8px; right: 8px; z-index: 99998; display: none; padding: 6px 12px; font-size: 13px;
    border: 1px solid #8b6a3a; border-radius: 999px; background: rgba(27,20,16,.85); color: #f4e4bf; font-family: Georgia, serif; cursor: pointer; }
</style>
<div id="tm-accueil">
  <div id="tm-parch">
    <h1>Taverne<br>des Héros</h1>
    <div class="tm-trait"></div>
    <div class="tm-sous">Bataille · Arène · Donjon</div>
    <button id="tm-google" disabled><span class="tm-g">G</span>Se connecter avec Google</button>
    <p id="tm-msg">Chargement…</p>
    <div id="tm-sceau">T</div>
  </div>
  <div id="tm-version">version mobile __VERSION__</div>
</div>
<button id="tm-compte" title="Se déconnecter">Déconnexion</button>
<div id="tm-tourner"><div class="tm-carte"><div class="tm-tel"></div>
  <div class="tm-titre">Tourne ton téléphone</div><div class="tm-texte">La Taverne se joue en largeur.</div></div></div>
<script type="module">
import { initializeApp } from '__SDK__/firebase-app.js';
import { getAuth, GoogleAuthProvider, signInWithPopup, onAuthStateChanged, signOut } from '__SDK__/firebase-auth.js';
import { getFirestore, doc, getDoc, setDoc, serverTimestamp } from '__SDK__/firebase-firestore.js';

const VERSION = '__VERSION__';
const SYNCHRO = /__CLES__/;
const B = window.__taverneBrut;
const app = initializeApp(__CONFIG__);
const auth = getAuth(app);
const db = getFirestore(app);
const $ = id => document.getElementById(id);
const msg = t => { $('tm-msg').textContent = t; };

// Le jeu ne doit tourner qu'une fois, et seulement après le chargement de la sauvegarde.
let jeuLance = false;
function lancerJeu() {
  if (jeuLance) return; jeuLance = true;
  // le parchemin reste affiché (« Ouverture de la Taverne… ») tant que les trois jeux se préparent
  $('tm-google').style.display = 'none';
  msg('Ouverture de la Taverne…');
  document.documentElement.appendChild($('tm-accueil'));
  $('tm-compte').style.display = 'block';
  document.body.classList.add('tm-jeu');
  document.documentElement.classList.add('tm-actif');
  document.documentElement.appendChild($('tm-tourner'));
  const source = $('taverne-jeu');
  const sc = document.createElement('script');
  sc.textContent = source.textContent;
  source.remove();
  document.body.appendChild(sc);
  const prets = [...document.querySelectorAll('iframe')].map(f => new Promise(ok => {
    if (f.__tmCharge === false) return ok();   // cadre vide (jeu chargé plus tard) : rien à attendre
    try { if (f.contentWindow.__taverneMobile && f.contentDocument.readyState === 'complete') return ok(); } catch (e) {}
    f.addEventListener('load', ok, { once: true });
  }));
  Promise.race([Promise.all(prets), new Promise(ok => setTimeout(ok, 30000))])
    .then(() => requestAnimationFrame(() => requestAnimationFrame(() => { $('tm-accueil').style.display = 'none'; })));
  ajuster(); addEventListener('resize', ajuster);
  zonesEnseignes();
  crochetsMemoire();
  garderEcranAllume();
  if (/[?&]mesure=[12]/.test(location.search)) compteurImages();
  // Plein écran au toucher (cache la barre du navigateur : le jeu gagne de la hauteur).
  // Sur un écran tactile, le navigateur ne l'accepte que quand le doigt QUITTE l'écran
  // (touchend / click), pas quand il le touche. Les jeux sont dans des cadres (iframes) :
  // on écoute aussi à l'intérieur.
  const pleinEcran = () => {
    const d = document.documentElement;
    if (document.fullscreenElement || document.webkitFullscreenElement) return;
    const demande = d.requestFullscreen ? d.requestFullscreen({ navigationUI: 'hide' })
                  : d.webkitRequestFullscreen ? d.webkitRequestFullscreen() : null;
    Promise.resolve(demande).then(() => {
      if (screen.orientation && screen.orientation.lock) screen.orientation.lock('landscape').catch(() => {});
    }).catch(() => {});
  };
  const ecouter = cible => ['touchend', 'click'].forEach(t => cible.addEventListener(t, pleinEcran, true));
  ecouter(document);
  const ecouterCadre = f => { try { ecouter(f.contentDocument); } catch (e) {} };
  document.querySelectorAll('iframe').forEach(f => { ecouterCadre(f); f.addEventListener('load', () => ecouterCadre(f)); });
}
// Le jeu est dessiné en 1920 x 1080 : on le réduit pour qu'il tienne dans l'écran,
// centré, avec des bords brun sombre qui se fondent dans le jeu.
function ajuster() {
  const W = document.documentElement.clientWidth || innerWidth, H = document.documentElement.clientHeight || innerHeight;
  const e = Math.min(W / 1920, H / 1080);
  const x = (W - 1920 * e) / 2, y = (H - 1080 * e) / 2;
  document.body.style.transformOrigin = '0 0';
  document.body.style.transform = 'translate(' + x + 'px,' + y + 'px) scale(' + e + ')';
}
addEventListener('orientationchange', () => setTimeout(ajuster, 300));

// L'écran ne se met pas en veille tant que la Taverne est ouverte (Wake Lock).
function garderEcranAllume() {
  let verrou = null;
  const demander = async () => {
    try { if (navigator.wakeLock && document.visibilityState === 'visible' && !verrou) {
      verrou = await navigator.wakeLock.request('screen');
      verrou.addEventListener('release', () => { verrou = null; });
    } } catch (e) { verrou = null; }
  };
  demander();
  document.addEventListener('visibilitychange', demander);
  document.addEventListener('click', demander, true);
}

// Diagnostic (adresse avec ?mesure=1) : images par seconde réellement affichées par le jeu visible.
function compteurImages() {
  const d = document.createElement('div');
  d.style.cssText = 'position:fixed;left:6px;top:6px;z-index:100001;padding:4px 8px;border-radius:6px;background:rgba(0,0,0,.75);color:#7f7;font:bold 14px monospace;pointer-events:none;white-space:pre';
  document.documentElement.appendChild(d);
  let n = 0, pire = 0, prec = performance.now(), t0 = prec;
  const compter = () => {
    const id = window.JEU_ACTIF && window.JEU_ACTIF();
    const w = id ? document.querySelector('iframe[style*="block"]') : null;
    n++; const t = performance.now(); pire = Math.max(pire, t - prec); prec = t;
    if (t - t0 >= 1000) {
      d.textContent = Math.round(n * 1000 / (t - t0)) + ' img/s • pire ' + Math.round(pire) + ' ms' + (/[?&]ips=30/.test(location.search) ? ' • 30' : ' • 60') + (/[?&]cpu=1/.test(location.search) ? ' • cpu' : '') + (/[?&]cpu=2/.test(location.search) ? ' • cpu2' : (/[?&]cpu=0/.test(location.search) ? ' • cpu0' : '')) + (window.__taverneBrut && window.__taverneBrut.get('__donjonCpu') === '1' ? ' • donjon:processeur' : '') + (/[?&]filtre=0/.test(location.search) ? ' • sans filtre' : '') + (/[?&]ombre=0/.test(location.search) ? ' • sans ombre' : '') + (/[?&]flou=1/.test(location.search) ? ' • flou' : '') + (/[?&]gpu=0/.test(location.search) ? ' • gpu0' : '') + ((/[?&]leger=([12])/.exec(location.search) || [])[1] ? ' • léger ' + /[?&]leger=([12])/.exec(location.search)[1] : '') + ' • ' + (id || 'taverne');
      n = 0; pire = 0; t0 = t;
      try {
        let tn = 0, tmo = 0;
        for (const fr of [window, ...[...document.querySelectorAll('iframe')].map(x => x.contentWindow)]) {
          const b = fr && fr.__tmBilan && fr.__tmBilan(); if (b) { tn += b.n; tmo += b.mo; }
        }
        d.textContent += '\ntoiles : ' + tn + ' • ' + tmo + ' Mo';
      } catch (e) {}
      const P = w && w.contentWindow.__tmProf;
      if (P && P.images() > 0) {
        const lignes = Object.entries(P.stats).map(([k, v]) => [k, v[0] / P.images()]).sort((a, b) => b[1] - a[1]).slice(0, 9);
        d.textContent += '\n' + lignes.map(([k, v]) => v.toFixed(1).padStart(6) + ' ms  ' + k).join('\n');
        if (P.pics.length) d.textContent += '\n— pics (blocages) —\n' + P.pics.join('\n');
        P.raz();
      }
    }
    (w ? w.contentWindow : window).requestAnimationFrame(compter);
  };
  requestAnimationFrame(compter);
}

// 🧠 Un seul gros jeu à la fois (mémoire graphique du téléphone) : le Donjon reste toujours chargé
// (la Taverne joue ses sons, la Bataille emprunte son dessin des personnages) ; l'Arène est chargée à la
// Taverne (elle anime une partie du menu) et dans l'Arène ; la Bataille seulement quand on y joue.
const VIDE = '<!DOCTYPE html><html><head></head><body></body></html>';
function chargerJeu(id) {
  const f = window.__tmCadres && window.__tmCadres[id];
  if (!f || f.__tmCharge) return Promise.resolve();
  f.__tmCharge = true;
  return new Promise(ok => {
    f.addEventListener('load', () => ok(), { once: true });
    f.srcdoc = window.__tmPrep(window.__tmHTML[id], id);
  }).then(() => new Promise(ok => setTimeout(ok, 200)));
}
function dechargerJeu(id) {
  const f = window.__tmCadres && window.__tmCadres[id];
  if (!f || id === 'donjon' || !f.__tmCharge) return;
  f.__tmCharge = false; f.srcdoc = VIDE;
}
window.__tmRelancerDonjon = function () {
  const f = window.__tmCadres && window.__tmCadres.donjon; if (!f) return;
  const dedans = window.JEU_ACTIF && window.JEU_ACTIF() === 'donjon';
  f.addEventListener('load', () => setTimeout(() => {
    if (dedans) { try { TM.dire('!donjon'); } catch (e) {} }
  }, 300), { once: true });
  f.srcdoc = window.__tmPrep(window.__tmHTML.donjon, 'donjon');
};
function crochetsMemoire() {
  const menu = window.afficherMenu;
  if (typeof menu === 'function') window.afficherMenu = function () {
    const r = menu.apply(this, arguments);
    if (!(window.JEU_ACTIF && window.JEU_ACTIF())) { dechargerJeu('bataille'); chargerJeu('arene'); }   // seulement si on est vraiment revenu au menu
    return r;
  };
}
async function ouvrirJeu(id) {
  if (window.JEU_ACTIF && window.JEU_ACTIF()) return;
  const f = window.__tmCadres && window.__tmCadres[id];
  if (f && !f.__tmCharge) { msg('Ouverture…'); $('tm-accueil').style.display = 'flex'; }
  if (id !== 'arene') dechargerJeu('arene');
  if (id !== 'bataille') dechargerJeu('bataille');
  await chargerJeu(id);
  $('tm-accueil').style.display = 'none';
  TM.dire('!' + id);
  try { window.basculer(id); } catch (e) { console.warn(e); }
}

// À la Taverne, toucher une enseigne lance ce jeu tout de suite (pas d'attente de vote en solo).
// Zones invisibles posées sur les trois enseignes (mêmes positions que dans dessinerMenu).
function zonesEnseignes() {
  const zones = (window.CONFIG && CONFIG.ORDRE || ['bataille', 'arene', 'donjon']).map((id, i) => {
    const z = document.createElement('div');
    z.className = 'tm-zone';
    z.style.cssText = 'position:absolute;left:' + (100 + i * 590) + 'px;top:340px;width:540px;height:570px;z-index:9000;cursor:pointer;';
    z.addEventListener('click', () => ouvrirJeu(id));
    document.body.appendChild(z);
    return z;
  });
  // dans un jeu : le toucher est cherché dans les zones que le jeu affiché vient de dessiner
  document.addEventListener('click', ev => {
    const id = window.JEU_ACTIF && window.JEU_ACTIF();
    if (!id) return;
    const f = [...document.querySelectorAll('iframe')].find(x => x.style.display === 'block');
    if (!f) return;
    const W = f.contentWindow, cv = W.document.querySelector('canvas');
    if (!cv || !W.__tmZones) return;
    const rf = f.getBoundingClientRect(), k = rf.width / f.offsetWidth;
    const rc = cv.getBoundingClientRect();
    const px = ((ev.clientX - rf.left) / k - rc.left) * cv.width / rc.width;
    const py = ((ev.clientY - rf.top) / k - rc.top) * cv.height / rc.height;
    const z = W.__tmZones;
    for (let i = z.length - 1; i >= 0; i--) {
      const a = z[i];
      if (px >= a.x && px <= a.x + a.w && py >= a.y && py <= a.y + a.h) {
        TM.dire(a.cmd);
        if (navigator.vibrate) try { navigator.vibrate(12); } catch (e) {}
        return;
      }
    }
  });
  setInterval(() => {
    const auMenu = !(window.JEU_ACTIF && window.JEU_ACTIF());
    zones.forEach(z => { z.style.display = auMenu ? 'block' : 'none'; });
  }, 250);
}

// ---------- sauvegarde en ligne ----------
let uid = null, minuterie = null, derniere = '';
// Le joueur dans le faux tchat : un pseudo tiré de son nom Google (jamais celui du streamer).
const TM = window.TM = { login: 'heros', nom: 'Héros',
  dire(msg) { window.__tmBus.dire(TM.login, TM.nom, msg, '#f0c674'); } };
function identite(u) {
  const nom = (u.displayName || 'Héros').split(' ')[0].slice(0, 16) || 'Héros';
  let login = nom.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9_]/g, '') || 'heros';
  if (login === 'ganollum' || login.startsWith('bot_')) login = 'j_' + login;
  TM.login = login; TM.nom = nom;
}
function instantane() {
  const d = {};
  for (const c of B.cles()) if (SYNCHRO.test(c)) { const v = B.get(c); if (v !== null) d[c] = v; }
  return d;
}
async function envoyer() {
  clearTimeout(minuterie); minuterie = null;
  if (!uid) return;
  const d = instantane();
  const texte = JSON.stringify(d);
  if (texte === derniere) return;
  if (texte.length > 900000) { console.warn('[Taverne mobile] sauvegarde trop grosse, non envoyée'); return; }
  try {
    await setDoc(doc(db, 'joueurs', uid), { donnees: d, maj: serverTimestamp(), version: VERSION }, { merge: true });
    derniere = texte;
  } catch (e) { console.warn('[Taverne mobile] envoi impossible', e); }
}
function plusTard() { if (uid && !minuterie) minuterie = setTimeout(envoyer, 5000); }
// Écritures faites par la page elle-même…
const origSet = Storage.prototype.setItem, origSuppr = Storage.prototype.removeItem;
Storage.prototype.setItem = function (c, v) { const r = origSet.call(this, c, v); if (this === localStorage && SYNCHRO.test(c)) plusTard(); return r; };
Storage.prototype.removeItem = function (c) { const r = origSuppr.call(this, c); if (this === localStorage && SYNCHRO.test(c)) plusTard(); return r; };
// …et par les trois jeux (iframes) : le navigateur prévient la page.
addEventListener('storage', e => { if (e.key && e.key.startsWith(B.prefixe) && SYNCHRO.test(e.key.slice(B.prefixe.length))) plusTard(); });
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') envoyer(); });

async function chargerSauvegarde(u) {
  msg('Chargement de ta sauvegarde…');
  const ref = doc(db, 'joueurs', u.uid);
  // délai de sécurité : si Firebase ne répond pas, on le dit au lieu de rester bloqué
  const snap = await Promise.race([getDoc(ref), new Promise((_, non) => setTimeout(() => non(new Error('délai')), 12000))]);
  // Un autre compte a joué sur ce téléphone : on repart propre.
  if (B.get('__compte') !== u.uid) { for (const c of B.cles()) B.suppr(c); B.set('__compte', u.uid); }
  if (snap.exists()) {
    const d = snap.data().donnees || {};
    for (const c of B.cles()) if (SYNCHRO.test(c) && !(c in d)) B.suppr(c);
    for (const [c, v] of Object.entries(d)) if (SYNCHRO.test(c) && typeof v === 'string') B.set(c, v);
    derniere = JSON.stringify(instantane());
  } else {
    await setDoc(ref, { pseudo: (u.displayName || 'Héros').slice(0, 40), creeLe: serverTimestamp(), maj: serverTimestamp(), version: VERSION, donnees: {} });
    derniere = '{}';
  }
}

async function entrer(u) {
  if (jeuLance) return;
  $('tm-google').disabled = true;
  try { await chargerSauvegarde(u); uid = u.uid; identite(u); lancerJeu(); }
  catch (e) {
    console.error(e);
    msg(e && e.message === 'délai' ? 'Le serveur met trop de temps à répondre. Touche le bouton pour réessayer.' : 'Impossible de charger ta sauvegarde. Vérifie ta connexion et réessaie.');
    $('tm-google').disabled = false;
  }
}
onAuthStateChanged(auth, u => {
  if (!u) { uid = null; $('tm-google').disabled = false; msg(''); return; }
  entrer(u);
});

$('tm-google').onclick = async () => {
  if (auth.currentUser) return entrer(auth.currentUser);   // déjà connecté : on réessaie juste de charger la sauvegarde
  $('tm-google').disabled = true; msg('Connexion…');
  try { await signInWithPopup(auth, new GoogleAuthProvider()); }
  catch (e) {
    $('tm-google').disabled = false;
    msg(e.code === 'auth/popup-blocked' ? 'Ton navigateur a bloqué la fenêtre Google : autorise-la et réessaie.'
      : e.code === 'auth/popup-closed-by-user' ? '' : 'Connexion impossible (' + (e.code || 'erreur') + ').');
  }
};
$('tm-compte').onclick = async () => {
  if (!confirm('Se déconnecter ? Ta progression est sauvegardée en ligne.')) return;
  await envoyer();
  await signOut(auth);
  for (const c of B.cles()) B.suppr(c);
  location.reload();
};
</script>
"""


# ---------------------------------------------------------------------------
# Compactage (option « brouiller le code ») : esbuild retire les commentaires,
# les espaces et raccourcit les noms internes. Les trois jeux, rangés sous forme
# de texte dans « const HTML = {...} », sont compactés un par un.
# esbuild : https://esbuild.github.io (sous Windows : npm install -g esbuild)
# ---------------------------------------------------------------------------
import json, os, shutil, subprocess

def trouver_esbuild():
    for c in (os.environ.get('ESBUILD'), shutil.which('esbuild'), shutil.which('esbuild.cmd'),
              '/opt/npm-tools/node_modules/esbuild/bin/esbuild'):
        if c and os.path.exists(c):
            return c
    return None

def esbuild(code, outil):
    r = subprocess.run([outil, '--minify', '--charset=utf8', '--legal-comments=none', '--loader=js'],
                       input=code.encode('utf-8'), capture_output=True)
    if r.returncode != 0:
        sys.exit('esbuild a refusé le code :\n' + r.stderr.decode('utf-8', 'replace'))
    return r.stdout.decode('utf-8').rstrip('\n')

ECHAPS = {'n': '\n', 't': '\t', 'r': '\r', 'b': '\b', 'f': '\f', 'v': '\v', '0': '\0'}

def lire_chaine_js(t, i):
    """Lit la chaîne JavaScript qui commence à t[i] (guillemet). Renvoie (texte, fin)."""
    q = t[i]; i += 1; out = []
    while True:
        ch = t[i]
        if ch == q:
            return ''.join(out), i + 1
        if ch == '\\':
            n = t[i + 1]
            if n == 'u':
                if t[i + 2] == '{':
                    j = t.index('}', i); out.append(chr(int(t[i + 3:j], 16))); i = j + 1; continue
                out.append(chr(int(t[i + 2:i + 6], 16))); i += 6; continue
            if n == 'x':
                out.append(chr(int(t[i + 2:i + 4], 16))); i += 4; continue
            if n == '\n':
                i += 2; continue
            out.append(ECHAPS.get(n, n)); i += 2; continue
        out.append(ch); i += 1

def ecrire_chaine_js(texte):
    j = json.dumps(texte, ensure_ascii=False)
    return (j.replace('</', '<\\/').replace('<!--', '<\\!--')
             .replace('\u2028', '\\u2028').replace('\u2029', '\\u2029'))

def compacter_document(doc, outil):
    def un(m):
        return '<script>' + esbuild(m.group(1), outil) + '</script>'
    return re.sub(r'<script>(.*?)</script>', un, doc, flags=re.S)

def compacter_jeu(code, outil):
    debut = code.index('const HTML = {')
    i = debut + len('const HTML = {')
    morceaux = []
    while True:
        m = re.compile(r'\s*([a-z]+)\s*:\s*').match(code, i)
        if not m:
            break
        texte, i = lire_chaine_js(code, m.end())
        morceaux.append((m.group(1), compacter_document(texte, outil)))
        m2 = re.compile(r'\s*(,|\})').match(code, i)
        i = m2.end()
        if m2.group(1) == '}':
            break
    nouveau = 'const HTML = {' + ', '.join('%s: %s' % (k, ecrire_chaine_js(v)) for k, v in morceaux) + '}'
    code = code[:debut] + nouveau + code[i:]
    return esbuild(code, outil)


def construire(source, cible, version, compacter=True):
    html = open(source, encoding='utf-8').read()

    def remplacer(ancien, nouveau, texte, compte=1):
        n = texte.count(ancien)
        if n != compte:
            sys.exit('Repère introuvable ou ambigu (%d fois au lieu de %d) : %r' % (n, compte, ancien[:60]))
        return texte.replace(ancien, nouveau)

    # Le patch, échappé pour vivre dans une chaîne JavaScript (cadres des jeux).
    patch_js = PATCH.replace('\\', '\\\\').replace("'", "\\'").replace('\n', '\\n').replace('</', '<\\/')

    # a) en-tête : écran adapté au téléphone + patch en tout premier
    html = remplacer('<meta charset="utf-8">',
                     '<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover">\n'
                     '<script>\n' + PATCH + '\n</script>', html)
    html = re.sub(r'<title>.*?</title>', '<title>Taverne des Héros – mobile %s</title>' % version, html, count=1)

    # b) plus de clé, plus de tchat
    html = remplacer('<script src="taverne-cle.js"></script>   <!-- ta clé Twitch (facultatif) -->',
                     '<!-- version mobile : pas de taverne-cle.js -->', html)

    # c) le gros script du jeu attend la connexion avant de démarrer
    debut = html.index('<!-- version mobile : pas de taverne-cle.js -->')
    i = html.index('<script>', debut)
    html = html[:i] + '<script type="text/plain" id="taverne-jeu">' + html[i + len('<script>'):]

    # d) chaque jeu (iframe) reçoit le même patch, avant son propre code
    # d) chaque jeu (iframe) reçoit le même patch, avant son propre code.
    #    Sur mobile, la Bataille n'est chargée qu'au moment où on y joue (mémoire graphique limitée) :
    #    window.__tmPrep / __tmHTML / __tmCadres permettent à la page de (dé)charger un jeu à la demande.
    html = remplacer('f.srcdoc = HTML[id];',
                     "window.__tmPrep = window.__tmPrep || ((h, id) => h.replace('<head>', '<head><script>window.__tmJeu = \"' + id + '\";<\\/script><script>' + '" + patch_js + "' + '<\\/script>'));"
                     " f.__tmCharge = id !== 'bataille';"
                     " f.srcdoc = f.__tmCharge ? window.__tmPrep(HTML[id], id) : '<!DOCTYPE html><html><head></head><body></body></html>';", html)
    html = remplacer('  cadres[id] = f;\n}\n', '  cadres[id] = f;\n}\nwindow.__tmHTML = HTML; window.__tmCadres = cadres;\n', html)

    # d2) en solo sur mobile, les bots arrivent au bout de 5 s (au lieu de 60 s)
    html = remplacer('const REMPLIR_SECONDES = 60;', 'const REMPLIR_SECONDES = 5;', html)
    html = remplacer('REMPLIR_SECONDES: 60,', 'REMPLIR_SECONDES: 5,', html, 2)

    # e) numéro de version affiché
    html = re.sub(r"(VERSION_SCENE = |VERSION_JEU = |const v = )'\d+\.\d+(\.\d+)?'", r"\1'%s'" % version, html)

    # e2) compactage du code du jeu (page + trois jeux)
    if compacter:
        outil = trouver_esbuild()
        if not outil:
            sys.exit("esbuild introuvable : installe-le (npm install -g esbuild) ou ajoute --clair pour ne pas compacter.")
        a = html.index('<script type="text/plain" id="taverne-jeu">') + len('<script type="text/plain" id="taverne-jeu">')
        b = html.rindex('</script>', 0, html.rindex('</body>'))
        code = compacter_jeu(html[a:b], outil)
        if '</script' in code.lower():
            sys.exit('Compactage : « </script » trouvé dans le code, arrêt par sécurité.')
        html = html[:a] + '\n' + code + '\n' + html[b:]

    # f) écran de connexion + Firebase, juste avant </body>
    ecran = (ECRAN.replace('__SDK__', SDK).replace('__CONFIG__', FIREBASE_CONFIG)
             .replace('__CLES__', CLES_SYNCHRO.replace('/', '\\/')).replace('__VERSION__', version))
    k = html.rindex('</body>')
    html = html[:k] + ecran + html[k:]

    open(cible, 'w', encoding='utf-8').write(html)
    print('OK :', cible)


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a != '--clair']
    if len(args) != 3:
        sys.exit(__doc__)
    construire(args[0], args[1], args[2], compacter='--clair' not in sys.argv)
