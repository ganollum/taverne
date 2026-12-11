# -*- coding: utf-8 -*-
"""
construire_site.py : fabrique jouer.html (Taverne des Héros jouable sur le site, sur PC)
directement à partir du fichier OBS, SANS JAMAIS LE MODIFIER.

Utilisation :
    python construire_site.py jeux-des-viewers-beta-1.71.html
    → fabrique jouer.html (la version est lue dans le nom du fichier).
    Ajoute --clair pour une page lisible (non compactée), pour tester.

Mise à jour : après une nouvelle version OBS, relance la même commande sur le nouveau
fichier. Si le jeu a changé à un endroit que le script touche, il s'arrête en disant
lequel (« Repère introuvable ») au lieu de fabriquer une page cassée.

Le jeu reste celui du stream. Le script fait seulement :
  1. retirer taverne-cle.js (aucune clé, aucun webhook dans la page publique) ;
  2. remplacer le tchat Twitch par un tchat local : les clics et les touches y
     écrivent les commandes, comme un viewer qui les taperait ;
  3. ranger les sauvegardes du site à part (préfixe « taverneWeb: »), pour ne jamais
     toucher celles du stream ;
  4. ajouter la connexion Google et la sauvegarde en ligne (Firebase) ;
  5. rendre cliquables les cartes de classe, les spés, !ok, les sorts, les places et le
     vote d'instance (on note où le jeu les dessine ; le dessin lui-même ne change pas) ;
  6. faire tourner la Bataille au rythme du stream : elle avance d'un pas par image, et un
     écran de PC à 120/144 Hz la ferait aller 2 à 3 fois trop vite ;
  7. avatars Twitch seulement pour les joueurs qui ont lié leur compte Twitch ;
  8. compacter le code (esbuild) ;
  9. parties à plusieurs : chaque joueur crée sa partie (les bots complètent l'équipe comme
     sur le stream) et d'autres peuvent la rejoindre. Son navigateur fait tourner le jeu
     comme l'OBS du stream ; les invités voient l'image et le son en direct, et leurs clics
     arrivent comme des commandes du tchat. Plus un tchat commun pour trouver des joueurs.
Aucun autre réglage du jeu n'est changé (délais, vitesse, affichage, sons).
"""
import json, os, re, shutil, subprocess, sys

# Images par seconde de la source navigateur dans OBS : la Bataille garde ce rythme sur le site.
IPS_STREAM = 60

# Application Twitch « Taverne des Heros Web » (ID client public, aucun secret ici)
TWITCH_CLIENT_ID = 'mf0luoe32j9nb26h86hrwc74p60p5w'

# Compte administrateur (Julien) : identifiant Firebase de son compte Google. Lui seul peut porter le
# pseudo du streamer (« ganollum ») et garder ses commandes réservées dans toutes les parties.
ADMIN_UID = 'eu594EoRVdXvgB9E6FH3EY8oK8N2'

# Projet Firebase « taverne-des-heros » (configuration publique : la sécurité vient des règles Firestore)
FIREBASE_CONFIG = """{
  apiKey: "AIzaSyDG6PYy0AdF2IShVVyfc3E8fiTHRb71S2M",
  authDomain: "taverne-des-heros-e014c.firebaseapp.com",
  projectId: "taverne-des-heros-e014c",
  storageBucket: "taverne-des-heros-e014c.firebasestorage.app",
  messagingSenderId: "503967098588",
  appId: "1:503967098588:web:00b527d3ab20427a1b7619"
}"""
SDK = "https://www.gstatic.com/firebasejs/10.14.1"

# Sauvegardes du jeu envoyées en ligne (les mêmes que la sauvegarde du jeu, sans la copie de secours).
CLES_SYNCHRO = r"^(?!battleProfilsAvantReset$)(battle.+|bossVictoires|bataille_victoires.*|taverneSaison.*|taverneExploits|taverne-calinette-file)$"

# ---------------------------------------------------------------------------
# Script ajouté en tout premier dans la page et dans chacun des trois jeux.
# ---------------------------------------------------------------------------
INJECTE = r"""(function () {
  if (window.__taverneSite) return; window.__taverneSite = true;
  var haut = window; try { if (window.top && window.top.document) haut = window.top; } catch (e) {}

  // 1) Sauvegardes du site rangées à part (préfixe) : celles du stream ne sont jamais touchées.
  var P = 'taverneWeb:';
  var S = Storage.prototype, g = S.getItem, s = S.setItem, r = S.removeItem, k = S.key, c = S.clear;
  var nb = Object.getOwnPropertyDescriptor(S, 'length').get;
  var L = null; try { L = window.localStorage; } catch (e) {}
  if (L) {
    var local = function (t) { return t === L; };
    var cles = function (t) { var a = [], n = nb.call(t); for (var i = 0; i < n; i++) { var x = k.call(t, i); if (x && x.indexOf(P) === 0) a.push(x.slice(P.length)); } return a; };
    S.getItem = function (x) { return local(this) ? g.call(this, P + x) : g.call(this, x); };
    S.setItem = function (x, v) { return local(this) ? s.call(this, P + x, v) : s.call(this, x, v); };
    S.removeItem = function (x) { return local(this) ? r.call(this, P + x) : r.call(this, x); };
    S.key = function (i) { if (!local(this)) return k.call(this, i); var a = cles(this); return i < a.length ? a[i] : null; };
    S.clear = function () { if (!local(this)) return c.call(this); var t = this; cles(t).forEach(function (x) { r.call(t, P + x); }); };
    Object.defineProperty(S, 'length', { configurable: true, get: function () { return local(this) ? cles(this).length : nb.call(this); } });
    window.__taverneBrut = { get: function (x) { return g.call(L, P + x); }, set: function (x, v) { s.call(L, P + x, v); },
      suppr: function (x) { r.call(L, P + x); }, cles: function () { return cles(L); }, prefixe: P };
  }

  // 2) Tchat local à la place du tchat Twitch : les jeux s'y connectent comme à Twitch,
  //    et reçoivent les commandes du joueur exactement comme celles d'un viewer.
  if (!haut.__tchat) haut.__tchat = { prises: [], dire: function (login, nom, msg) {
    var ligne = '@badges=;color=#f0c674;display-name=' + nom + ' :' + login + '!' + login + '@' + login +
                '.tmi.twitch.tv PRIVMSG #ganollum :' + msg + '\r\n';
    this.prises.slice().forEach(function (p) { if (p.readyState === 1 && p.onmessage) { try { p.onmessage({ data: ligne }); } catch (e) { console.error(e); } } });
  } };
  var WS = window.WebSocket;
  window.WebSocket = function (u, p) {
    if (String(u).indexOf('twitch.tv') >= 0) {
      var f = { readyState: 0, url: u, send: function () {}, close: function () { f.readyState = 3; },
                addEventListener: function () {}, removeEventListener: function () {} };
      haut.__tchat.prises.push(f);
      setTimeout(function () { f.readyState = 1; if (f.onopen) try { f.onopen({}); } catch (e) {} }, 30);
      return f;
    }
    return p === undefined ? new WS(u) : new WS(u, p);
  };
  window.WebSocket.CONNECTING = 0; window.WebSocket.OPEN = 1; window.WebSocket.CLOSING = 2; window.WebSocket.CLOSED = 3;

  // 9) Son : chaque moteur de son du jeu garde aussi une copie de ce qu'il joue, que l'hôte d'une partie
  //    envoie à ses invités (ce qu'on entend ne change pas).
  ['AudioContext', 'webkitAudioContext'].forEach(function (nom) {
    var A = window[nom]; if (!A || A.__copie) return;
    if (!haut.__sonOrig) haut.__sonOrig = A;
    var B = function (o) {
      var a = o === undefined ? new A() : new A(o);
      try {
        var sortie = a.createGain(), copie = a.createMediaStreamDestination();
        sortie.connect(a.destination); sortie.connect(copie);
        Object.defineProperty(a, 'destination', { configurable: true, get: function () { return sortie; } });
        (haut.__fluxSon = haut.__fluxSon || []).push(copie.stream);
        if (haut.__nouveauSon) haut.__nouveauSon(copie.stream);
      } catch (e) {}
      return a;
    };
    B.prototype = A.prototype; B.__copie = true; window[nom] = B;
  });

  // 7) Avatars Twitch : seulement pour les joueurs qui ont lié leur compte Twitch (haut.__avatars),
  //    jamais d'après un simple prénom (on afficherait la photo d'un inconnu).
  var F = window.fetch && window.fetch.bind(window);
  if (F) window.fetch = function (u, o) {
    var adr = String(u && u.url || u);
    if (adr.indexOf('decapi.me') >= 0) {
      var qui = ''; try { qui = decodeURIComponent(adr.split('/').pop().split('?')[0]).toLowerCase(); } catch (e) {}
      var a = haut.__avatars && haut.__avatars[qui];
      return Promise.resolve(new Response(a || ''));
    }
    return F(u, o);
  };
  // l'image d'un avatar est demandée « partageable », sinon l'hôte ne pourrait plus envoyer l'image du jeu
  var dSrc = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, 'src');
  if (dSrc && dSrc.set) Object.defineProperty(HTMLImageElement.prototype, 'src', { configurable: true, get: dSrc.get,
    set: function (v) { if (String(v).indexOf('https://static-cdn.jtvnw.net/') === 0 && !this.crossOrigin) this.crossOrigin = 'anonymous'; dSrc.set.call(this, v); } });

  // 6) + 5) Boucle d'images : la Bataille garde le rythme du stream ; à chaque nouvelle image,
  //    on repart d'une liste vide d'endroits cliquables.
  var rAF = window.requestAnimationFrame && window.requestAnimationFrame.bind(window);
  var cadence = window.__jeu === 'bataille' ? 1000 / __IPS__ : 0, prochaine = 0;
  if (rAF && window !== haut) window.requestAnimationFrame = function (cb) {
    return rAF(function boucle(t) {
      if (cadence) {
        if (t < prochaine - 1) { rAF(boucle); return; }
        prochaine = Math.max(prochaine + cadence, t - cadence);
      }
      if (window.__nouvelleImage) window.__nouvelleImage(t);
      cb(t);
    });
  };

  // 5) Endroits cliquables de l'Arène et du Donjon : on note où le jeu dessine ses cartes de
  //    classe, spés, !ok, sorts, places et cartes d'instance, et la commande qui va avec.
  //    Le dessin n'est pas modifié (chaque fonction du jeu est appelée telle quelle).
  if (window !== haut) window.addEventListener('load', function () {
    var lire = function (n) { try { return (0, eval)('(function(){ try { return ' + n + '; } catch (e) { return undefined; } })'); } catch (e) { return function () {}; } };
    var lireS = lire('S'), lireCtx = lire('ctx'), lireRegles = lire('REGLES');
    var suivre = function (n, f) {
      var o; try { o = (0, eval)(n); } catch (e) { return; }
      if (typeof o !== 'function') return;
      window.__fn = f(o); try { (0, eval)(n + ' = window.__fn'); } catch (e) {}
    };
    var zones = [], dernierT = -1, rr = null, ligne = null, rangee = null, rangeeY = 0;
    window.__zones = [];
    var zone = function (x, y, w, h, cmd, qui) {
      var cx = lireCtx(); if (!cx || !cx.canvas || !cx.canvas.isConnected) return;
      var m = cx.getTransform(), x1 = m.a * x + m.c * y + m.e, y1 = m.b * x + m.d * y + m.f;
      var x2 = m.a * (x + w) + m.c * (y + h) + m.e, y2 = m.b * (x + w) + m.d * (y + h) + m.f;
      zones.push({ x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1), cmd: cmd, qui: qui || null });
    };
    // une image sans dessin (le jeu dessine à 30 images/s) garde les endroits de la précédente
    // les pseudos des joueurs : relus une fois par image (pas à chaque texte dessiné)
    var parNom = {}, E = null;
    var relire = function () {
      E = lireS(); parNom = {};
      var js = E ? [].concat(E.joueurs || [], E.inscrits || []) : [];
      for (var i = 0; i < js.length; i++) if (js[i] && js[i].nom) parNom[js[i].nom] = js[i];
    };
    window.__nouvelleImage = function (t) { if (t !== dernierT) { dernierT = t; if (zones.length) window.__zones = zones; zones = []; rangee = null; relire(); } };
    var UTILES = { '⏳ !ok': 1, '!ok': 1, 'DOS (boss)': 1, 'DANS LE DOS': 1, 'AVANT': 1, 'ARRIÈRE': 1 };
    suivre('rrect', function (o) { return function (x, y, w, h) { rr = [x, y, w, h]; return o.apply(this, arguments); }; });
    suivre('ligneUI', function (o) { return function (x, y, w, h) { ligne = [x, y, w, h]; return o.apply(this, arguments); }; });
    suivre('toucheUI', function (o) { return function (x, yc, txt) {
      if (/^!([1-9]|1[0-2])$/.test(txt) && ligne) zone(ligne[0], ligne[1], ligne[2], ligne[3], txt);      // une ligne de sort
      return o.apply(this, arguments); }; });
    suivre('texte', function (o) { return function (str, x, y) {
      var res = o.apply(this, arguments);
      if (typeof str !== 'string') return res;
      // la plupart des textes (dégâts, journal, noms de sorts…) ne sont pas des boutons : on s'arrête tout de suite
      var j = parNom[str];
      if (!j && !rangee && !UTILES[str] && str.charCodeAt(0) !== 9876 && str.indexOf('!vote ') !== 0) return res;
      if (str.indexOf('⚔ MODE HÉROÏQUE') === 0) { if (rr && E && E.vote) zone(rr[0], rr[1], rr[2], rr[3], '!hero'); return res; }
      if (str.length > 60) return res;
      if (j) { rangee = j; rangeeY = y; }                                     // la rangée d'un joueur dans le panneau
      else if (rangee && rr && rangee.classe) {                               // ses boutons de spé et son !ok
        var R = lireRegles(), specs = R && R.CLASSES[rangee.classe] ? R.CLASSES[rangee.classe].specs : [];
        var dessous = rr[1] >= rangeeY - 25 && rr[1] <= rangeeY + 70;
        for (var q = 0; dessous && q < specs.length; q++) if (specs[q].nom === str) { zone(rr[0], rr[1], rr[2], rr[3], '!spe ' + (q + 1), rangee.login); break; }
        if (str === '⏳ !ok') { var cx = lireCtx(), w = cx ? cx.measureText(str).width : 60; zone(x - w - 30, y - 20, w + 60, 40, '!ok', rangee.login); }
      }
      if (str === '!ok' && rr) zone(rr[0], rr[1], rr[2], rr[3], '!ok');
      var np = { 'DOS (boss)': 1, 'DANS LE DOS': 1, 'AVANT': 2, 'ARRIÈRE': 3 }[str];      // cases du panneau des places
      if (np && ligne && ligne[3] === 56 && Math.abs(x - (ligne[0] + 32)) < 3) zone(ligne[0], ligne[1], ligne[2], ligne[3], '!pos ' + np);
      if (/^!vote [1-5]$/.test(str) && E && E.vote) zone(x - 128, 222, 256, 660, str);   // une carte d'instance (Donjon)
      return res; }; });
    suivre('dessinerPlaquePos', function (o) { return function (n, x, y) {         // plaques des places au sol (Donjon)
      var res = o.apply(this, arguments);
      if (n >= 1 && n <= 3 && typeof x === 'number') zone(x - 130, y - 22, 260, 44, '!pos ' + n);
      return res; }; });
    var cartes = function (o, grille) { return function (x0, y0, W, H) {          // galerie des classes
      var res = o.apply(this, arguments);
      var R = lireRegles(); if (!R) return res;
      var n = R.ORDRE.length;
      if (grille || (arguments[6] !== true && H >= 360)) {
        var cw = W / 5, top = y0 + 44, ch = (H - 44) / 2;
        for (var i = 0; i < n; i++) zone(x0 + (i % 5) * cw + 5, top + Math.floor(i / 5) * ch + 4, cw - 10, ch - 8, '!classe ' + (i + 1));
      } else {
        var cw2 = W / n;
        for (var q = 0; q < n; q++) zone(x0 + cw2 * q + 5, y0 + 34, cw2 - 10, H - 34, '!classe ' + (q + 1));
      }
      return res; }; };
    suivre('dessinerGrilleClasses', function (o) { return cartes(o, true); });
    suivre('dessinerGalerieClasses', function (o) { return function (x0, y0, W, H, cmd, compact) {
      if (!compact && H >= 360) return o.apply(this, arguments);     // passe par dessinerGrilleClasses
      return cartes(o, false).apply(this, arguments); }; });
  });
})();"""

# ---------------------------------------------------------------------------
# Écran de connexion (parchemin), mise à l'échelle de la fenêtre, souris, sauvegarde en ligne.
# ---------------------------------------------------------------------------
PAGE = r"""
<style>
  html { background: #000; overflow: hidden; width: 100%; height: 100%; }
  body.tm-jeu { position: fixed; left: 0; top: 0; margin: 0; }
  /* les clics passent tous par la page (qui sait quoi cliquer dans le jeu affiché) */
  body.tm-jeu iframe { pointer-events: none !important; }
  body.tm-main, body.tm-main *, #tm-vue.tm-main video { cursor: pointer !important; }
  #tm-accueil { position: fixed; inset: 0; z-index: 99999; display: flex; align-items: center; justify-content: center;
    background: radial-gradient(ellipse at 50% 45%, #6b4a2e, #2b1b10 75%); font-family: Georgia, 'Times New Roman', serif; }
  #tm-parch { position: relative; box-sizing: border-box; width: min(82vw, 330px); padding: 44px 22px 52px; text-align: center;
    background: linear-gradient(#f4e4bf, #e6cf9c); border-radius: 6px; color: #3d2a14;
    box-shadow: 0 12px 28px rgba(0,0,0,.6), inset 0 0 30px rgba(150,100,40,.35); }
  #tm-parch.tm-large { width: min(92vw, 440px); }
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
  #tm-version { position: fixed; bottom: 14px; left: 0; right: 0; text-align: center; font-size: 12px; color: #f4e4bf; opacity: .5; }
  /* accueil après connexion : jouer seul, créer ou rejoindre un salon */
  #tm-lobby { display: none; margin-top: 18px; }
  #tm-lobby .tm-bonjour { margin: 0 0 14px; font-size: 15px; }
  .tm-bouton { display: inline-block; padding: 10px 18px; font: 16px Georgia, serif; border: 0; border-radius: 999px; background: #6e1f12;
    color: #f4e4bf; cursor: pointer; box-shadow: 0 3px 8px rgba(0,0,0,.35); }
  .tm-bouton:hover { background: #8a2a18; } .tm-bouton:disabled { opacity: .55; cursor: default; }
  .tm-bouton.tm-petit { padding: 7px 14px; font-size: 14px; }
  .tm-bloc { margin: 14px 0 0; padding-top: 14px; border-top: 1px dashed #b8955c; }
  .tm-case { display: block; margin-top: 8px; font-size: 13px; cursor: pointer; }
  .tm-ligne { display: flex; gap: 8px; justify-content: center; align-items: center; }
  #tm-code { width: 120px; padding: 8px 10px; font: 16px Georgia, serif; text-transform: uppercase; text-align: center;
    border: 1px solid #8b6a3a; border-radius: 6px; background: #fbf1d8; color: #3d2a14; }
  .tm-titre2 { margin: 16px 0 6px; font-weight: bold; color: #6e1f12; }
  #tm-liste { max-height: 170px; overflow: auto; font-size: 14px; }
  #tm-liste .tm-salon { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 6px 8px; margin: 4px 0;
    border-radius: 6px; background: rgba(139,106,58,.15); text-align: left; }
  #tm-lmsg { min-height: 18px; margin: 10px 0 0; font-size: 14px; color: #8e2b18; }
  #tm-deco { display: inline-block; margin-top: 12px; font-size: 12px; color: #6b4a2e; text-decoration: underline; cursor: pointer; }
  /* barre du haut pendant le jeu */
  #tm-barre { position: fixed; top: 8px; right: 8px; z-index: 99998; display: none; flex-direction: column; align-items: flex-end; gap: 4px; }
  #tm-deroulant { display: none; flex-direction: column; align-items: stretch; gap: 4px; min-width: 210px; padding: 6px; border-radius: 10px;
    background: rgba(27,20,16,.92); border: 1px solid #8b6a3a; box-shadow: 0 8px 20px rgba(0,0,0,.5); }
  #tm-deroulant.ouvert { display: flex; }
  #tm-deroulant button { text-align: left; border-radius: 6px !important; }
  #tm-barre button { padding: 6px 12px; font-size: 13px; border: 1px solid #8b6a3a; border-radius: 999px;
    background: rgba(27,20,16,.85); color: #f4e4bf; font-family: Georgia, serif; cursor: pointer; }
  #tm-barre button:hover { background: rgba(110,31,18,.9); }
  #tm-info { position: fixed; top: 46px; right: 240px; z-index: 99998; display: none; max-width: 320px; padding: 8px 12px; border-radius: 8px;
    background: rgba(27,20,16,.9); border: 1px solid #8b6a3a; color: #f4e4bf; font: 14px Georgia, serif; }
  .tm-tw { margin: -6px 0 14px; font-size: 13px; }
  .tm-tw a { color: #6b4a2e; text-decoration: underline; cursor: pointer; }
  .tm-bouton.tm-violet { background: #6441a5; } .tm-bouton.tm-violet:hover { background: #7a55c0; }
  /* tchat de la Taverne (accueil + panneau dans le jeu) */
  .tm-fil { height: 150px; overflow-y: auto; padding: 6px 8px; margin-bottom: 6px; text-align: left; font-size: 13px; line-height: 1.35;
    border-radius: 6px; background: rgba(139,106,58,.15); word-wrap: break-word; }
  .tm-fil .tm-m { margin: 2px 0; } .tm-fil .tm-h { opacity: .55; font-size: 11px; } .tm-fil b { color: #6e1f12; }
  .tm-saisie { flex: 1; padding: 7px 9px; font: 14px Georgia, serif; border: 1px solid #8b6a3a; border-radius: 6px; background: #fbf1d8; color: #3d2a14; }
  #tm-panneau { position: fixed; top: 46px; right: 240px; z-index: 99997; display: none; width: 340px; padding: 10px; border-radius: 10px;
    background: rgba(244,228,191,.96); border: 1px solid #8b6a3a; box-shadow: 0 8px 20px rgba(0,0,0,.5); font-family: Georgia, serif; color: #3d2a14; }
  #tm-panneau .tm-fil { height: 46vh; }
  #tm-panneau .tm-titre2 { margin: 0 0 6px; }
  /* vue d'un invité : la partie de l'hôte, en direct */
  #tm-vue { display: none; position: fixed; inset: 0; z-index: 9500; background: #1b1410; }
  #tm-vue video { width: 100%; height: 100%; object-fit: contain; display: block; }
  #tm-attente { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; color: #f4e4bf;
    font: 20px Georgia, serif; pointer-events: none; }
</style>
<div id="tm-accueil">
  <div id="tm-parch">
    <h1>Taverne<br>des Héros</h1>
    <div class="tm-trait"></div>
    <div class="tm-sous">Bataille · Arène · Donjon</div>
    <button id="tm-google" disabled><span class="tm-g">G</span>Se connecter avec Google</button>
    <p id="tm-msg">Chargement…</p>
    <div id="tm-lobby">
      <p class="tm-bonjour">Bienvenue, <b id="tm-nom"></b> !</p>
      <p id="tm-tw" class="tm-tw"></p>
      <div id="tm-jouer">
      <div>
        <button class="tm-bouton" id="tm-creer">Créer une partie</button>
        <label class="tm-case"><input type="checkbox" id="tm-public" checked> ouverte à tous (sinon, seulement avec le code)</label>
      </div>
      <div class="tm-bloc tm-ligne">
        <input id="tm-code" maxlength="8" placeholder="TAV-0000" autocomplete="off">
        <button class="tm-bouton tm-petit" id="tm-rejoindre">Rejoindre</button>
      </div>
      <div class="tm-titre2">Parties ouvertes</div>
      <div id="tm-liste"><i>Aucune partie ouverte pour le moment.</i></div>
      <div class="tm-titre2">Tchat de la Taverne</div>
      <div class="tm-fil" id="tm-fil-a"></div>
      <div class="tm-ligne"><input class="tm-saisie" id="tm-saisie-a" maxlength="200" placeholder="Écris un message…" autocomplete="off"><button class="tm-bouton tm-petit" id="tm-envoi-a">Envoyer</button></div>
      </div>
      <p id="tm-lmsg"></p>
      <a id="tm-deco">Se déconnecter</a>
    </div>
    <div id="tm-sceau">T</div>
  </div>
  <div id="tm-version">version __VERSION__</div>
</div>
<div id="tm-barre">
  <button id="tm-menu">☰ Menu</button>
  <div id="tm-deroulant">
    <button id="tm-salon" style="display:none" title="Cliquer pour copier le code de la partie"></button>
    <button id="tm-tchat">💬 Tchat</button>
    <button id="tm-plein" title="F11 marche aussi">⛶ Plein écran</button>
    <button id="tm-retour">🏠 Retour à l'accueil</button>
    <button id="tm-quitter" style="display:none"></button>
    <button id="tm-compte">🚪 Déconnexion</button>
  </div>
</div>
<div id="tm-info"></div>
<div id="tm-panneau"><div class="tm-titre2">Tchat de la Taverne</div><div class="tm-fil" id="tm-fil-j"></div>
  <div class="tm-ligne"><input class="tm-saisie" id="tm-saisie-j" maxlength="200" placeholder="Écris un message… (Entrée)" autocomplete="off"><button class="tm-bouton tm-petit" id="tm-envoi-j">Envoyer</button></div></div>
<div id="tm-vue"><video id="tm-video" autoplay playsinline></video><div id="tm-attente">Connexion au salon…</div></div>
<script type="module">
import { initializeApp } from '__SDK__/firebase-app.js';
import { getAuth, GoogleAuthProvider, signInWithPopup, onAuthStateChanged, signOut } from '__SDK__/firebase-auth.js';
import { getFirestore, doc, getDoc, setDoc, addDoc, updateDoc, deleteDoc, collection, query, where, orderBy, limit, onSnapshot, serverTimestamp } from '__SDK__/firebase-firestore.js';

const VERSION = '__VERSION__';
const TWITCH_ID = '__TWITCH__';
const ADMIN_UID = '__ADMIN__';   // compte de Julien : seul « ganollum » possible, pouvoirs du streamer partout
// Retour de Twitch après « Lier mon compte Twitch » : le jeton arrive dans l'adresse ; on l'enlève tout de suite.
let jetonTwitch = null;
(() => {
  const h = new URLSearchParams(location.hash.slice(1));
  if (!h.get('access_token') && !h.get('error')) return;
  const attendu = sessionStorage.getItem('taverneEtatTwitch'); sessionStorage.removeItem('taverneEtatTwitch');
  if (h.get('access_token') && attendu && h.get('state') === attendu) jetonTwitch = h.get('access_token');
  history.replaceState(null, '', location.pathname + location.search);
})();
const SYNCHRO = /__CLES__/;
const B = window.__taverneBrut;
const app = initializeApp(__CONFIG__);
const auth = getAuth(app);
const db = getFirestore(app);
const $ = id => document.getElementById(id);
const msg = t => { $('tm-msg').textContent = t; };
const msgL = t => { $('tm-lmsg').textContent = t; };
const ORDRE = () => (window.CONFIG && CONFIG.ORDRE) || ['bataille', 'arene', 'donjon'];
const ENSEIGNES = i => ({ x: 100 + i * 590, y: 340, w: 540, h: 570 });   // mêmes positions que dans dessinerMenu
let infoMinuterie = null;
function info(t) { const d = $('tm-info'); d.textContent = t; d.style.display = 'block'; clearTimeout(infoMinuterie); infoMinuterie = setTimeout(() => { d.style.display = 'none'; }, 5000); }

// ===================================================================================
// Le jeu (seul ou hôte d'un salon) : il ne tourne qu'une fois, après le chargement de la sauvegarde.
// ===================================================================================
let jeuLance = null;
function lancerJeu() {
  if (jeuLance) return jeuLance;
  // le parchemin reste affiché (« Ouverture de la Taverne… ») tant que les trois jeux se préparent
  $('tm-lobby').style.display = 'none'; $('tm-parch').classList.remove('tm-large');
  msg('Ouverture de la Taverne…');
  document.documentElement.appendChild($('tm-accueil'));
  document.documentElement.appendChild($('tm-barre'));
  document.documentElement.appendChild($('tm-info'));
  document.documentElement.appendChild($('tm-panneau'));
  $('tm-barre').style.display = 'flex';
  document.body.classList.add('tm-jeu');
  const source = $('taverne-jeu');
  const sc = document.createElement('script');
  sc.textContent = source.textContent;
  source.remove();
  document.body.appendChild(sc);
  const prets = [...document.querySelectorAll('iframe')].map(f => new Promise(ok => {
    try { if (f.contentWindow.__taverneSite && f.contentDocument.readyState === 'complete') return ok(); } catch (e) {}
    f.addEventListener('load', ok, { once: true });
  }));
  ajuster(); addEventListener('resize', ajuster);
  souris();
  jeuLance = Promise.race([Promise.all(prets), new Promise(ok => setTimeout(ok, 30000))])
    .then(() => new Promise(ok => requestAnimationFrame(() => requestAnimationFrame(() => { $('tm-accueil').style.display = 'none'; ok(); }))));
  return jeuLance;
}
// Le jeu est dessiné en 1920 x 1080 : on le met à la taille de la fenêtre, centré.
function ajuster() {
  const W = document.documentElement.clientWidth || innerWidth, H = document.documentElement.clientHeight || innerHeight;
  const e = Math.min(W / 1920, H / 1080);
  const x = (W - 1920 * e) / 2, y = (H - 1080 * e) / 2;
  document.body.style.transformOrigin = '0 0';
  document.body.style.transform = 'translate(' + x + 'px,' + y + 'px) scale(' + e + ')';
}
$('tm-menu').onclick = ev => { ev.stopPropagation(); $('tm-deroulant').classList.toggle('ouvert'); };
$('tm-deroulant').addEventListener('click', () => setTimeout(() => $('tm-deroulant').classList.remove('ouvert'), 0));
document.addEventListener('click', ev => { if (!ev.target.closest || !ev.target.closest('#tm-barre')) $('tm-deroulant').classList.remove('ouvert'); });
// retour à l'accueil (pour rejoindre ou créer une autre partie) : on sauvegarde, on ferme sa partie aux autres
$('tm-retour').onclick = async () => {
  if (I.actif) { envoyerHote({ t: 'bye' }); setTimeout(() => finInvite(''), 1500); return; }
  if (!confirm('Retourner à l\'accueil ? Ta partie s\'arrête' + (H.invites.size ? ' et les joueurs connectés seront déconnectés' : '') + '. Ta progression est sauvegardée.')) return;
  if (H.code) fermerSalon();
  await envoyer();
  location.reload();
};
$('tm-plein').onclick = () => {
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  else document.documentElement.requestFullscreen().catch(() => {});
};

// 🖱 Souris (et clavier) : à la Taverne, cliquer une enseigne lance ce jeu ; dans un jeu, le clic
// est cherché dans les zones que le jeu affiché vient de dessiner.
function ouvrirJeu(id) {
  if (window.JEU_ACTIF && window.JEU_ACTIF()) return;
  TM.dire('!' + id);
}
const cadreVisible = () => [...document.querySelectorAll('iframe')].find(x => x.style.display === 'block');
// une zone sert à tout le monde, ou seulement au joueur de sa rangée (spé, « !ok » sous son pseudo)
const pourMoi = (qui, login) => !qui || qui === login;
function zoneSous(ev) {
  const id = window.JEU_ACTIF && window.JEU_ACTIF();
  if (!id) return null;
  const f = cadreVisible();
  if (!f) return null;
  const W = f.contentWindow, cv = W.document.querySelector('canvas');
  if (!cv || !W.__zones) return null;
  const rf = f.getBoundingClientRect(), k = rf.width / f.offsetWidth;
  const rc = cv.getBoundingClientRect();
  const px = ((ev.clientX - rf.left) / k - rc.left) * cv.width / rc.width;
  const py = ((ev.clientY - rf.top) / k - rc.top) * cv.height / rc.height;
  const z = W.__zones;
  for (let i = z.length - 1; i >= 0; i--) {
    const a = z[i];
    if (pourMoi(a.qui, TM.login) && px >= a.x && px <= a.x + a.w && py >= a.y && py <= a.y + a.h) return a;
  }
  return null;
}
function souris() {
  const enseignes = ORDRE().map((id, i) => {
    const r = ENSEIGNES(i), z = document.createElement('div');
    z.className = 'tm-zone';
    z.style.cssText = 'position:absolute;left:' + r.x + 'px;top:' + r.y + 'px;width:' + r.w + 'px;height:' + r.h + 'px;z-index:9000;cursor:pointer;';
    z.addEventListener('click', () => ouvrirJeu(id));
    document.body.appendChild(z);
    return z;
  });
  document.addEventListener('click', ev => {
    if (I.actif || (ev.target.closest && ev.target.closest('#tm-barre, .tm-zone, #tm-accueil'))) return;
    const a = zoneSous(ev); if (a) TM.dire(a.cmd);
  });
  // curseur « main » sur tout ce qui est cliquable
  let dernier = null;
  document.addEventListener('mousemove', ev => { dernier = ev; });
  setInterval(() => {
    const auMenu = !(window.JEU_ACTIF && window.JEU_ACTIF());
    enseignes.forEach(z => { z.style.display = auMenu ? 'block' : 'none'; });
    document.body.classList.toggle('tm-main', !auMenu && !!dernier && !!zoneSous(dernier));
  }, 120);
  // ⌨ touches 1 à 9 : le sort du même numéro (comme taper !1 à !9 dans le tchat)
  document.addEventListener('keydown', ev => {
    if (I.actif || ev.ctrlKey || ev.altKey || ev.metaKey || ev.repeat || /INPUT|TEXTAREA/.test(ev.target.tagName)) return;
    if (!(window.JEU_ACTIF && window.JEU_ACTIF())) return;
    if (/^[1-9]$/.test(ev.key)) TM.dire('!' + ev.key);
  });
}

// ===================================================================================
// Sauvegarde en ligne
// ===================================================================================
let uid = null, minuterie = null, derniere = '';
// Le joueur dans le faux tchat : son prénom Google, comme un pseudo Twitch (jamais celui du streamer).
// Dans un salon, l'hôte départage deux « Julien » (julien, julien2) le temps de la partie.
const TM = window.TM = { login: 'heros', nom: 'Heros',
  dire(msg) { window.__tchat.dire(TM.login, TM.nom, msg, '#f0c674'); } };
const propreNom = t => String(t || '').normalize('NFC').replace(/[^\p{L}\p{N}_-]/gu, '').slice(0, 16);
let TWITCH = null;   // compte Twitch lié : { id, login, nom, avatar }
window.__avatars = {};
function identite(u) {
  window.__avatars = {};
  if (TWITCH && /^[a-z0-9_]{2,25}$/.test(TWITCH.login)) {   // pseudo et avatar Twitch (vérifiés par Twitch au moment du lien)
    TM.login = TWITCH.login; TM.nom = propreNom(TWITCH.nom) || TWITCH.login;
    if (TM.login === 'ganollum' && u.uid !== ADMIN_UID) { TM.login = 'faux_ganollum'; TM.nom = 'faux_ganollum'; }
    if (/^https:\/\/static-cdn\.jtvnw\.net\//.test(TWITCH.avatar || '')) window.__avatars[TM.login] = TWITCH.avatar;
    return;
  }
  const nom = propreNom((u.displayName || '').split(' ')[0]) || 'Heros';
  let base = nom.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9_]/g, '').slice(0, 18) || 'heros';
  if (base === 'ganollum') base = 'faux_ganollum'; else if (base.startsWith('bot_')) base = 'j_' + base;   // le compte du streamer ne se prend que par Twitch
  TM.login = base;
  TM.nom = nom;
}
// la progression suit le joueur quand son pseudo change (lien ou fin du lien avec Twitch)
function deplacerProgression(de, vers) {
  if (de.login === vers.login && de.nom === vers.nom) return;
  for (const F of FICHES) {
    const obj = lireJ(F.cle, true); if (!obj) continue;
    const cible = F.sous ? obj[F.sous] : obj; if (!cible) continue;
    const a = F.id(de), b = F.id(vers);
    if (a === b || !(a in cible)) continue;
    if (!(b in cible)) cible[b] = cible[a];
    if (cible[b] && typeof cible[b] === 'object' && 'nom' in cible[b]) cible[b].nom = vers.nom;
    delete cible[a];
    B.set(F.cle, JSON.stringify(obj));
  }
}
function lierTwitch() {
  const etat = Array.from(crypto.getRandomValues(new Uint8Array(12)), n => n.toString(16).padStart(2, '0')).join('');
  sessionStorage.setItem('taverneEtatTwitch', etat);
  location.href = 'https://id.twitch.tv/oauth2/authorize?response_type=token&client_id=' + TWITCH_ID +
    '&redirect_uri=' + encodeURIComponent(location.origin + location.pathname) + '&scope=&state=' + etat;
}
async function finirLienTwitch(u) {
  const jeton = jetonTwitch; jetonTwitch = null;
  try {
    const r = await fetch('https://api.twitch.tv/helix/users', { headers: { 'Authorization': 'Bearer ' + jeton, 'Client-Id': TWITCH_ID } });
    const t = r.ok ? ((await r.json()).data || [])[0] : null;
    if (!t) throw new Error('réponse Twitch ' + r.status);
    const avant = { login: TM.login, nom: TM.nom };
    TWITCH = { id: t.id, login: String(t.login).toLowerCase(), nom: t.display_name || t.login, avatar: t.profile_image_url || '' };
    identite(u);
    deplacerProgression(avant, { login: TM.login, nom: TM.nom });
    await setDoc(doc(db, 'joueurs', u.uid), { twitch: TWITCH }, { merge: true });
    await envoyer();
    return 'Compte Twitch lié : tu joues maintenant sous le pseudo ' + TM.nom + '.';
  } catch (e) { console.warn('[Taverne] Twitch', e); return 'Le lien avec Twitch n\'a pas marché. Réessaie.'; }
  finally {   // le jeton ne sert qu'une fois : on le rend à Twitch
    fetch('https://id.twitch.tv/oauth2/revoke', { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: 'client_id=' + TWITCH_ID + '&token=' + encodeURIComponent(jeton) }).catch(() => {});
  }
}
function majTwitch() {
  const z = $('tm-tw'); z.textContent = '';
  if (TWITCH) {
    z.append('Compte Twitch : ');
    const b = document.createElement('b'); b.textContent = TWITCH.nom; z.append(b);
  } else {   // obligatoire pour jouer : chacun joue sous son vrai pseudo Twitch, avec son avatar
    const t = document.createElement('div'); t.textContent = 'Pour jouer, lie ton compte Twitch : tu joueras sous ton pseudo Twitch, avec ton avatar. (À faire une seule fois.)';
    t.style.margin = '0 0 10px';
    const b = document.createElement('button'); b.className = 'tm-bouton tm-violet';
    b.textContent = 'Lier mon compte Twitch'; b.onclick = lierTwitch; z.append(t, b);
  }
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
  if (texte.length > 900000) { console.warn('[Taverne PC] sauvegarde trop grosse, non envoyée'); return; }
  try {
    await setDoc(doc(db, 'joueurs', uid), { donnees: d, maj: serverTimestamp(), version: VERSION }, { merge: true });
    derniere = texte;
  } catch (e) { console.warn('[Taverne PC] envoi impossible', e); }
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
  // Un autre compte a joué dans ce navigateur : on repart propre.
  if (B.get('__compte') !== u.uid) { for (const c of B.cles()) B.suppr(c); B.set('__compte', u.uid); }
  TWITCH = snap.exists() && snap.data().twitch && snap.data().twitch.login ? snap.data().twitch : null;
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

// ===================================================================================
// Accueil : jouer seul, créer un salon, rejoindre un salon (code ou liste)
// ===================================================================================
let dansLobby = false, arretListe = null;
function afficherLobby(texte) {
  dansLobby = true;
  $('tm-accueil').style.display = 'flex';
  $('tm-google').style.display = 'none'; msg('');
  $('tm-parch').classList.add('tm-large');
  $('tm-lobby').style.display = 'block';
  $('tm-nom').textContent = TWITCH ? TM.nom : ((auth.currentUser && auth.currentUser.displayName) || '').split(' ')[0]; majTwitch();
  $('tm-jouer').style.display = TWITCH ? '' : 'none';
  ['tm-creer', 'tm-rejoindre'].forEach(id => { $(id).disabled = false; });
  msgL(texte || '');
  if (!TWITCH) return;
  demarrerTchat();
  ecouterListe();
}
function quitterLobby() {
  dansLobby = false;
  if (arretListe) { arretListe(); arretListe = null; }
}
const vivant = s => { const m = s.maj && s.maj.toMillis ? s.maj.toMillis() : 0; return Date.now() - m < 3 * 60000; };
const NOMS_JEUX = { bataille: 'Bataille', arene: 'Arène', donjon: 'Donjon', taverne: 'à la Taverne' };
function ecouterListe() {
  if (arretListe) return;
  arretListe = onSnapshot(query(collection(db, 'salons'), where('public', '==', true)), snap => {
    const l = $('tm-liste'); l.textContent = '';
    const salons = snap.docs.map(d => ({ code: d.id, ...d.data() })).filter(s => vivant(s) && s.hote !== uid);
    if (!salons.length) { l.innerHTML = '<i>Aucune partie ouverte pour le moment.</i>'; return; }
    for (const s of salons) {
      const ligne = document.createElement('div'); ligne.className = 'tm-salon';
      const t = document.createElement('span');
      t.textContent = 'Partie de ' + (s.nomHote || '?') + ' · ' + (NOMS_JEUX[s.jeu] || '') + ' · ' + (s.joueurs || 1) + '/' + (s.max || 5);
      const b = document.createElement('button'); b.className = 'tm-bouton tm-petit'; b.textContent = 'Rejoindre';
      b.disabled = (s.joueurs || 1) >= (s.max || 5);
      b.onclick = () => rejoindre(s.code);
      ligne.append(t, b); l.appendChild(ligne);
    }
  }, e => { console.warn('[Taverne PC] liste des salons', e); $('tm-liste').innerHTML = '<i>Liste des salons indisponible.</i>'; });
}
$('tm-creer').onclick = async () => {
  quitterLobby();
  const pub = $('tm-public').checked;
  await lancerJeu();
  try { await ouvrirSalon(pub); }
  catch (e) { console.error(e); info('Impossible d\'ouvrir ta partie aux autres (' + (e.code || e.message || 'erreur') + '). Tu joues avec les bots.'); }
};
$('tm-rejoindre').onclick = () => rejoindre($('tm-code').value);
$('tm-code').addEventListener('keydown', e => { if (e.key === 'Enter') rejoindre($('tm-code').value); });
$('tm-deco').onclick = () => $('tm-compte').onclick();

// ===================================================================================
// Salons (multijoueur). L'hôte fait tourner la partie comme l'OBS du stream ; ses invités la voient
// en direct (image + son) et leurs clics arrivent chez lui comme des commandes du tchat.
// Firestore sert seulement à se trouver (salon + poignée de main) ; la partie passe en direct
// entre navigateurs (WebRTC).
// ===================================================================================
const MAX_INVITES = 4;   // l'hôte + 4 amis = une équipe de Donjon
const ICE = [{ urls: 'stun:stun.l.google.com:19302' }, { urls: 'stun:stun1.l.google.com:19302' }];
const CHIFFRES = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
const nouveauCode = () => 'TAV-' + Array.from(crypto.getRandomValues(new Uint8Array(4)), n => CHIFFRES[n % CHIFFRES.length]).join('');
function attendreIce(pc) {
  if (pc.iceGatheringState === 'complete') return Promise.resolve();
  return new Promise(ok => {
    const f = () => { if (pc.iceGatheringState === 'complete') { pc.removeEventListener('icegatheringstatechange', f); ok(); } };
    pc.addEventListener('icegatheringstatechange', f);
    setTimeout(ok, 3000);
  });
}
// Fiches de progression rangées par joueur. L'invité apporte les siennes en arrivant ; l'hôte les
// range chez lui le temps de la partie et lui renvoie ce qui a changé (XP, butin, or, victoires).
const FICHES = [
  { cle: 'battleProfils', id: j => j.login },                    // niveaux, équipement, or, honneur
  { cle: 'bossVictoires', id: j => j.login },                    // victoires au Donjon
  { cle: 'battleVictoires', id: j => j.login },                  // victoires en Arène
  { cle: 'bataille_victoires_ganollum', id: j => j.nom.toLowerCase() },   // victoires de la Bataille (rangées par pseudo affiché)
  { cle: 'taverneSaisonPoints', id: j => j.login, sous: 'parLogin' },     // points de la saison
];
const lireJ = (cle, brut) => { try { return JSON.parse((brut ? B.get(cle) : localStorage.getItem(cle)) || 'null'); } catch (e) { return null; } };

// ------------------------------- côté hôte -------------------------------
const H = { code: null, ref: null, invites: new Map(), capture: null, arrets: [], jeu: undefined, majT: 0 };
function demarrerCapture() {
  if (H.capture) return H.capture;
  const cv = document.createElement('canvas'); cv.width = 1920; cv.height = 1080;
  const g = cv.getContext('2d'), menu = $('menu');
  const peindre = () => {
    g.fillStyle = '#1b1410'; g.fillRect(0, 0, 1920, 1080);
    if (menu) g.drawImage(menu, 0, 0, 1920, 1080);
    document.querySelectorAll('iframe').forEach(f => {
      if (f.style.display === 'none') return;
      try { const c = f.contentDocument.querySelector('canvas'); if (c && c.width) g.drawImage(c, 0, 0, 1920, 1080); } catch (e) {}
    });
  };
  const boucle = () => { if (H.invites.size) peindre(); requestAnimationFrame(boucle); };
  peindre(); requestAnimationFrame(boucle);
  const image = cv.captureStream(30).getVideoTracks()[0];
  try { image.contentHint = 'detail'; } catch (e) {}
  // le son : tous les moteurs de son du jeu sont mélangés en une seule piste
  const A = window.__sonOrig || window.AudioContext, mix = new A(), dest = mix.createMediaStreamDestination();
  const brancher = s => { try { if (s.getAudioTracks().length) mix.createMediaStreamSource(s).connect(dest); } catch (e) {} };
  (window.__fluxSon || []).forEach(brancher);
  window.__nouveauSon = brancher;
  mix.resume().catch(() => {});
  H.capture = { flux: new MediaStream([image, dest.stream.getAudioTracks()[0]]), mix };
  return H.capture;
}
async function ouvrirSalon(pub) {
  demarrerCapture();
  let code = null;
  for (let i = 0; i < 5 && !code; i++) { const c = nouveauCode(); if (!(await getDoc(doc(db, 'salons', c))).exists()) code = c; }
  if (!code) throw new Error('aucun code libre');
  H.code = code; H.ref = doc(db, 'salons', code);
  await setDoc(H.ref, { hote: uid, nomHote: TM.nom, public: !!pub, jeu: 'taverne', joueurs: 1, max: 1 + MAX_INVITES,
                        version: VERSION, cree: serverTimestamp(), maj: serverTimestamp() });
  H.arrets.push(onSnapshot(collection(db, 'salons', code, 'invites'), snap => {
    snap.docChanges().forEach(ch => { if (ch.type !== 'removed') traiterInvite(ch.doc.id, ch.doc.data(), ch.doc.ref); });
  }, e => console.warn('[Taverne PC] invités', e)));
  const t1 = setInterval(envoyerEtat, 150), t2 = setInterval(() => H.invites.forEach(renvoyerProfils), 2000);
  const t3 = setInterval(() => majSalon(true), 60000), t4 = setInterval(suivreJeu, 300);
  H.arrets.push(() => { clearInterval(t1); clearInterval(t2); clearInterval(t3); clearInterval(t4); });
  $('tm-salon').style.display = ''; $('tm-quitter').style.display = ''; $('tm-quitter').textContent = '🔒 Fermer aux autres joueurs';
  $('tm-quitter').onclick = () => { if (confirm('Fermer ta partie aux autres ? Les joueurs connectés seront déconnectés, tu continues avec les bots.')) fermerSalon(); };
  majBouton();
  info('Partie ' + code + (pub ? ' ouverte à tous.' : ' privée : donne le code à tes amis.'));
}
function majBouton() {
  if (!H.code) return;
  $('tm-salon').textContent = '🔑 ' + H.code + ' · ' + (1 + H.invites.size) + '/' + (1 + MAX_INVITES) + ' joueurs (copier)';
  $('tm-salon').onclick = () => { navigator.clipboard && navigator.clipboard.writeText(H.code).then(() => info('Code ' + H.code + ' copié.'), () => {}); };
}
function majSalon(force) {
  if (!H.ref) return;
  const now = Date.now(); if (!force && now - H.majT < 3000) return; H.majT = now;
  const jeu = (window.JEU_ACTIF && window.JEU_ACTIF()) || 'taverne';
  updateDoc(H.ref, { joueurs: 1 + H.invites.size, jeu, maj: serverTimestamp() }).catch(e => console.warn('[Taverne PC] salon', e));
}
function fermerSalon() {
  if (!H.code) return;
  H.invites.forEach(j => { envoyerA(j, { t: 'ferme' }); retirer(j, null); });
  H.arrets.forEach(f => { try { f(); } catch (e) {} }); H.arrets = [];
  deleteDoc(H.ref).catch(() => {});
  H.code = null; H.ref = null;
  $('tm-salon').style.display = 'none'; $('tm-quitter').style.display = 'none';
  info('Ta partie est fermée aux autres.');
}
addEventListener('pagehide', () => { envoyer(); if (H.ref) deleteDoc(H.ref).catch(() => {}); if (I.ref) deleteDoc(I.ref).catch(() => {}); });
// pseudo et identifiant libres dans ce salon (sa progression reste rangée sous son vrai pseudo chez lui)
function placeLibre(login, nom, uidInvite) {
  const pris = new Set([TM.login, ...[...H.invites.values()].map(j => j.login)]);
  if (uidInvite !== ADMIN_UID) pris.add('ganollum');   // le pseudo du streamer (et ses pouvoirs) : seulement le vrai compte de Julien
  const noms = new Set([TM.nom.toLowerCase(), ...[...H.invites.values()].map(j => j.nom.toLowerCase())]);
  if (!pris.has(login) && !noms.has(nom.toLowerCase())) return { login, nom };
  for (let k = 2; ; k++) if (!pris.has(login + k) && !noms.has((nom + k).toLowerCase())) return { login: login + k, nom: nom + k };
}
async function traiterInvite(id, d, ref) {
  let j = H.invites.get(id);
  if (j) {   // l'invité a répondu à notre proposition
    if (d.reponse && j.pc && !j.pc.remoteDescription) j.pc.setRemoteDescription({ type: 'answer', sdp: d.reponse }).catch(e => { console.warn(e); retirer(j, null); });
    return;
  }
  if (d.offre || d.refus || !H.code) return;   // déjà traité (ou salon fermé)
  const login = String(d.login || '');
  const nom = propreNom(d.nom);
  if (!/^[a-z0-9_]{2,30}$/.test(login) || !nom || [...H.invites.values()].some(x => x.uid === id)) {
    updateDoc(ref, { refus: 'invalide' }).catch(() => {}); return;
  }
  if (H.invites.size >= MAX_INVITES) { updateDoc(ref, { refus: 'complet' }).catch(() => {}); return; }
  const faux = login === 'ganollum' && id !== ADMIN_UID;
  const place = placeLibre(faux ? 'faux_ganollum' : login, faux ? 'faux_ganollum' : nom, id);
  j = { uid: id, login: place.login, nom: place.nom, ref, pc: null, canal: null, envoye: '', profilRecu: false, jeu: null };
  if (/^https:\/\/static-cdn\.jtvnw\.net\//.test(String(d.avatar || ''))) window.__avatars[j.login] = String(d.avatar);
  H.invites.set(id, j); majBouton();
  try {
    const pc = j.pc = new RTCPeerConnection({ iceServers: ICE });
    const flux = demarrerCapture().flux;
    flux.getTracks().forEach(t => pc.addTrack(t, flux));
    const canal = j.canal = pc.createDataChannel('jeu');
    canal.onopen = () => { envoyerA(j, { t: 'bienvenue', nom: j.nom, code: H.code }); setTimeout(() => { if (!j.profilRecu) { j.profilRecu = true; suivreJeu(true); } }, 3000); };
    canal.onmessage = e => recuDeInvite(j, e.data);
    canal.onclose = () => retirer(j, j.nom + ' a quitté le salon.');
    pc.onconnectionstatechange = () => {
      if (pc.connectionState === 'connected') {
        deleteDoc(ref).catch(() => {});
        pc.getSenders().forEach(s => {
          if (!s.track || s.track.kind !== 'video') return;
          const p = s.getParameters(); if (!p.encodings || !p.encodings.length) p.encodings = [{}];
          p.encodings[0].maxBitrate = 3500000; p.encodings[0].maxFramerate = 30;
          s.setParameters(p).catch(() => {});
        });
      }
      if (pc.connectionState === 'failed' || pc.connectionState === 'closed') retirer(j, 'Connexion perdue avec ' + j.nom + '.');
    };
    await pc.setLocalDescription(await pc.createOffer());
    await attendreIce(pc);
    await updateDoc(ref, { offre: pc.localDescription.sdp });
    setTimeout(() => { if (H.invites.get(id) === j && pc.connectionState !== 'connected') retirer(j, j.nom + ' n\'a pas pu se connecter.'); }, 30000);
  } catch (e) { console.warn('[Taverne PC] invité', e); retirer(j, null); }
}
function envoyerA(j, m) { try { if (j.canal && j.canal.readyState === 'open') j.canal.send(JSON.stringify(m)); } catch (e) {} }
function recuDeInvite(j, txt) {
  let m; try { m = JSON.parse(txt); } catch (e) { return; }
  if (m.t === 'cmd' && typeof m.c === 'string') {
    const c = m.c.replace(/[\r\n]/g, ' ').trim().slice(0, 60);
    if (c.startsWith('!')) window.__tchat.dire(j.login, j.nom, c, '#8ad0ff');
  } else if (m.t === 'profil' && !j.profilRecu && m.d && typeof m.d === 'object') {
    injecterProfil(j, m.d); j.profilRecu = true;
    info(j.nom + ' a rejoint le salon.'); majSalon(true);
    suivreJeu(true);
  } else if (m.t === 'bye') {
    renvoyerProfils(j); setTimeout(() => retirer(j, j.nom + ' a quitté le salon.'), 300);
  }
}
// les jeux gardent quelques compteurs en mémoire : on les relit après avoir touché aux fiches
function rafraichirJeux() {
  document.querySelectorAll('iframe').forEach(f => {
    const w = f.contentWindow; if (!w) return;
    const ordre = { donjon: "scores = JSON.parse(localStorage.getItem('bossVictoires') || '{}')", arene: 'relireProfils()',
                    bataille: "victoires = JSON.parse(localStorage.getItem(CLE_SCORES) || '{}')" }[w.__jeu];
    if (ordre) try { w.eval(ordre); } catch (e) {}
  });
}
function injecterProfil(j, d) {
  for (const F of FICHES) {
    if (!(F.cle in d)) continue;
    let obj = lireJ(F.cle) || {};
    if (F.sous) {
      const v = d[F.cle]; if (!v || typeof v !== 'object') continue;
      if (!obj.mois) continue;                                   // pas encore de saison chez l'hôte
      if (v.mois !== obj.mois) continue;                         // points d'une autre saison : on repart de zéro
      (obj[F.sous] = obj[F.sous] || {})[F.id(j)] = v.v;
    } else obj[F.id(j)] = d[F.cle];
    try { localStorage.setItem(F.cle, JSON.stringify(obj)); } catch (e) {}
  }
  rafraichirJeux();
}
function entreesDe(j) {
  const d = {};
  for (const F of FICHES) {
    const obj = lireJ(F.cle); if (!obj) continue;
    if (F.sous) { const v = obj[F.sous] && obj[F.sous][F.id(j)]; if (v !== undefined) d[F.cle] = { mois: obj.mois, v }; }
    else if (obj[F.id(j)] !== undefined) d[F.cle] = obj[F.id(j)];
  }
  return d;
}
function renvoyerProfils(j) {
  if (!j.profilRecu) return;
  const d = entreesDe(j), s = JSON.stringify(d);
  if (s !== j.envoye) { envoyerA(j, { t: 'p', d }); j.envoye = s; }
}
function retirer(j, texte) {
  if (j.retire) return; j.retire = true;
  renvoyerProfils(j);
  setTimeout(() => { try { j.pc && j.pc.close(); } catch (e) {} }, 200);
  H.invites.delete(j.uid);
  deleteDoc(j.ref).catch(() => {});
  // ses fiches ne restent pas dans la sauvegarde de l'hôte
  for (const F of FICHES) {
    const obj = lireJ(F.cle); if (!obj) continue;
    const cible = F.sous ? obj[F.sous] : obj;
    if (cible && F.id(j) in cible) { delete cible[F.id(j)]; try { localStorage.setItem(F.cle, JSON.stringify(obj)); } catch (e) {} }
  }
  rafraichirJeux();
  majBouton(); majSalon(true);
  if (texte) info(texte);
}
// les invités suivent l'hôte : quand il entre dans un jeu, ils y sont inscrits
function suivreJeu(force) {
  const a = (window.JEU_ACTIF && window.JEU_ACTIF()) || null;
  if (a !== H.jeu || force) { if (a !== H.jeu) majSalon(true); H.jeu = a; }
  if (!a) { H.invites.forEach(j => { j.jeu = null; }); return; }
  H.invites.forEach(j => {
    if (!j.profilRecu || j.jeu === a) return;
    j.jeu = a; window.__tchat.dire(j.login, j.nom, '!' + a, '#8ad0ff');
  });
}
// ce que voient les invités pour cliquer : le jeu affiché et ses zones cliquables
let dernierEtat = '', dernierEtatT = 0;
function envoyerEtat() {
  if (!H.invites.size) return;
  const a = (window.JEU_ACTIF && window.JEU_ACTIF()) || null;
  let z = [];
  const f = a && cadreVisible();
  if (f && f.contentWindow.__zones) z = f.contentWindow.__zones.map(o => [Math.round(o.x), Math.round(o.y), Math.round(o.w), Math.round(o.h), o.cmd, o.qui]);
  const s = JSON.stringify({ t: 'e', a, z, o: ORDRE() });
  const now = Date.now();
  if (s === dernierEtat && now - dernierEtatT < 2000) return;
  dernierEtat = s; dernierEtatT = now;
  H.invites.forEach(j => { try { if (j.canal && j.canal.readyState === 'open') j.canal.send(s); } catch (e) {} });
}

// ------------------------------- côté invité -------------------------------
const I = { actif: false, code: null, ref: null, pc: null, canal: null, arret: null, etat: null, minuterie: null, fini: false };
const normaliserCode = c => { c = String(c || '').toUpperCase().replace(/[^A-Z0-9]/g, ''); if (c.startsWith('TAV')) c = c.slice(3); return c.length === 4 ? 'TAV-' + c : null; };
async function rejoindre(saisi) {
  const code = normaliserCode(saisi);
  if (!code) { msgL('Le code ressemble à TAV-4821.'); return; }
  if (I.actif) return;
  ['tm-creer', 'tm-rejoindre'].forEach(id => { $(id).disabled = true; });
  msgL('Recherche du salon…');
  try {
    const s = await getDoc(doc(db, 'salons', code));
    const d = s.exists() ? s.data() : null;
    if (!d || !vivant(d)) return afficherLobby('Salon introuvable ou fermé.');
    if (d.hote === uid) return afficherLobby('C\'est ton propre salon.');
    if ((d.joueurs || 1) >= (d.max || 5)) return afficherLobby('Ce salon est complet.');
    Object.assign(I, { actif: true, fini: false, code, ref: doc(db, 'salons', code, 'invites', uid), pc: null, canal: null, etat: null });
    await setDoc(I.ref, { login: TM.login, nom: TM.nom, avatar: window.__avatars[TM.login] || '', t: serverTimestamp() });
    msgL('En attente de l\'hôte…');
    I.arret = onSnapshot(I.ref, snap => {
      const v = snap.data(); if (!v || I.fini) return;
      if (v.refus) return finInvite(v.refus === 'complet' ? 'Ce salon est complet.' : 'L\'hôte n\'a pas accepté la connexion.');
      if (v.offre && !I.pc) repondre(v.offre);
    }, e => finInvite('Connexion au salon impossible.'));
    I.minuterie = setTimeout(() => { if (!I.connecte) finInvite('L\'hôte ne répond pas. Réessaie dans un moment.'); }, 30000);
  } catch (e) { console.error(e); I.actif = false; afficherLobby('Connexion au salon impossible (' + (e.code || 'erreur') + ').'); }
}
async function repondre(offre) {
  const pc = I.pc = new RTCPeerConnection({ iceServers: ICE });
  pc.ontrack = e => { const v = $('tm-video'); if (e.streams[0] && v.srcObject !== e.streams[0]) { v.srcObject = e.streams[0]; v.play().catch(() => {}); } };
  pc.ondatachannel = e => {
    const c = I.canal = e.channel;
    c.onopen = () => envoyerHote({ t: 'profil', d: monProfil() });
    c.onmessage = ev => recuDeHote(ev.data);
    c.onclose = () => finInvite(I.ferme ? 'L\'hôte a fermé le salon.' : 'Le salon est fermé.');
  };
  pc.onconnectionstatechange = () => {
    if (pc.connectionState === 'connected' && !I.connecte) { I.connecte = true; clearTimeout(I.minuterie); if (I.arret) { I.arret(); I.arret = null; } afficherVue(); }
    if (pc.connectionState === 'failed') finInvite('Connexion impossible avec l\'hôte (réseau trop fermé ?).');
  };
  try {
    await pc.setRemoteDescription({ type: 'offer', sdp: offre });
    await pc.setLocalDescription(await pc.createAnswer());
    await attendreIce(pc);
    await updateDoc(I.ref, { reponse: pc.localDescription.sdp });
  } catch (e) { console.error(e); finInvite('Connexion au salon impossible.'); }
}
function envoyerHote(m) { try { if (I.canal && I.canal.readyState === 'open') I.canal.send(JSON.stringify(m)); } catch (e) {} }
function monProfil() {
  const d = {}, moi = { login: TM.login, nom: TM.nom };
  for (const F of FICHES) {
    const obj = lireJ(F.cle, true); if (!obj) continue;
    if (F.sous) { const v = obj[F.sous] && obj[F.sous][F.id(moi)]; if (v !== undefined) d[F.cle] = { mois: obj.mois, v }; }
    else if (obj[F.id(moi)] !== undefined) d[F.cle] = obj[F.id(moi)];
  }
  return d;
}
function appliquerProfil(d) {
  const moi = { login: TM.login, nom: TM.nom };
  for (const F of FICHES) {
    if (!(F.cle in d)) continue;
    let obj = lireJ(F.cle, true) || {};
    if (F.sous) {
      const v = d[F.cle]; if (!v || typeof v !== 'object') continue;
      if (obj.mois !== v.mois) obj = { mois: v.mois, [F.sous]: {} };
      (obj[F.sous] = obj[F.sous] || {})[F.id(moi)] = v.v;
    } else obj[F.id(moi)] = d[F.cle];
    B.set(F.cle, JSON.stringify(obj));
  }
  plusTard();
}
function recuDeHote(txt) {
  let m; try { m = JSON.parse(txt); } catch (e) { return; }
  if (m.t === 'e') I.etat = m;
  else if (m.t === 'p' && m.d) appliquerProfil(m.d);
  else if (m.t === 'bienvenue') { I.nomSalon = m.nom; }
  else if (m.t === 'ferme') I.ferme = true;
}
function afficherVue() {
  quitterLobby();
  document.documentElement.appendChild($('tm-vue'));
  document.documentElement.appendChild($('tm-barre'));
  document.documentElement.appendChild($('tm-info'));
  document.documentElement.appendChild($('tm-panneau'));
  $('tm-vue').style.display = 'block'; $('tm-accueil').style.display = 'none';
  $('tm-barre').style.display = 'flex';
  $('tm-salon').style.display = ''; $('tm-salon').textContent = '🔑 ' + I.code; $('tm-salon').onclick = () => {};
  $('tm-quitter').style.display = 'none';   // « Retour à l'accueil » fait quitter la partie
  $('tm-quitter').onclick = () => { envoyerHote({ t: 'bye' }); $('tm-quitter').disabled = true; setTimeout(() => finInvite(''), 1500); };
  const v = $('tm-video');
  v.onplaying = () => { $('tm-attente').style.display = 'none'; };
  info('Tu as rejoint le salon ' + I.code + '.' + (I.nomSalon && I.nomSalon !== TM.nom ? ' Ton pseudo ici : ' + I.nomSalon + '.' : ''));
}
// clic sur l'image : on retrouve le point du jeu (1920 x 1080) et la zone dessinée à cet endroit
function pointJeu(ev) {
  const v = $('tm-video'), r = v.getBoundingClientRect();
  const k = Math.min(r.width / 1920, r.height / 1080), w = 1920 * k, h = 1080 * k;
  const x = (ev.clientX - r.left - (r.width - w) / 2) / k, y = (ev.clientY - r.top - (r.height - h) / 2) / k;
  return x < 0 || y < 0 || x > 1920 || y > 1080 ? null : { x, y };
}
function commandeSous(ev) {
  const p = pointJeu(ev), e = I.etat; if (!p || !e) return null;
  if (!e.a) {   // à la Taverne : les enseignes (un vote pour ce jeu)
    const ordre = e.o || ORDRE();
    for (let i = 0; i < ordre.length; i++) { const r = ENSEIGNES(i); if (p.x >= r.x && p.x <= r.x + r.w && p.y >= r.y && p.y <= r.y + r.h) return '!' + ordre[i]; }
    return null;
  }
  for (let i = e.z.length - 1; i >= 0; i--) {
    const [x, y, w, h, cmd, qui] = e.z[i];
    if (pourMoi(qui, TM.login) && p.x >= x && p.x <= x + w && p.y >= y && p.y <= y + h) return cmd;
  }
  return null;
}
$('tm-vue').addEventListener('click', ev => { if (!I.connecte) return; const c = commandeSous(ev); if (c) envoyerHote({ t: 'cmd', c }); });
$('tm-vue').addEventListener('mousemove', ev => { $('tm-vue').classList.toggle('tm-main', !!(I.connecte && commandeSous(ev))); });
document.addEventListener('keydown', ev => {
  if (!I.connecte || ev.ctrlKey || ev.altKey || ev.metaKey || ev.repeat || /INPUT|TEXTAREA/.test(ev.target.tagName)) return;
  if (I.etat && I.etat.a && /^[1-9]$/.test(ev.key)) envoyerHote({ t: 'cmd', c: '!' + ev.key });
});
function finInvite(texte) {
  if (I.fini) return; I.fini = true;
  clearTimeout(I.minuterie);
  if (I.arret) { I.arret(); I.arret = null; }
  try { I.pc && I.pc.close(); } catch (e) {}
  if (I.ref) deleteDoc(I.ref).catch(() => {});
  envoyer();
  const v = $('tm-video'); try { v.srcObject = null; } catch (e) {}
  $('tm-vue').style.display = 'none'; $('tm-attente').style.display = 'flex';
  $('tm-barre').style.display = 'none'; $('tm-quitter').disabled = false;
  Object.assign(I, { actif: false, connecte: false, ferme: false, code: null, ref: null, pc: null, canal: null, etat: null });
  afficherLobby(texte);
}

// ===================================================================================
// Tchat de la Taverne : un seul fil pour tous les joueurs, pour discuter et trouver des partenaires.
// Les 40 derniers messages ; un message toutes les 3 s au plus, 200 signes.
// ===================================================================================
let tchatLance = false, dernierEnvoi = 0, nonLus = 0;
function demarrerTchat() {
  if (tchatLance) return; tchatLance = true;
  onSnapshot(query(collection(db, 'tchat'), orderBy('t', 'desc'), limit(40)), snap => {
    const msgs = snap.docs.map(d => d.data()).reverse();
    ['tm-fil-a', 'tm-fil-j'].forEach(id => {
      const fil = $(id), enBas = fil.scrollHeight - fil.scrollTop - fil.clientHeight < 30;
      fil.textContent = '';
      for (const m of msgs) {
        const l = document.createElement('div'); l.className = 'tm-m';
        const ms = m.t && m.t.toMillis ? m.t.toMillis() : Date.now(), d = new Date(ms);
        const h = document.createElement('span'); h.className = 'tm-h'; h.textContent = String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0') + ' ';
        const n = document.createElement('b'); n.textContent = (m.nom || '?') + ' : ';
        l.append(h, n, document.createTextNode(String(m.texte || '')));
        fil.appendChild(l);
      }
      if (enBas || !fil.dataset.vu) { fil.scrollTop = fil.scrollHeight; fil.dataset.vu = '1'; }
    });
    const ajoutes = snap.docChanges().filter(c => c.type === 'added').length;
    if (tchatLance === 'pret' && $('tm-panneau').style.display !== 'block' && ajoutes) { nonLus += ajoutes; $('tm-tchat').textContent = '💬 Tchat (' + nonLus + ')'; $('tm-menu').textContent = '☰ Menu · 💬 ' + nonLus; }
    tchatLance = 'pret';
  }, e => console.warn('[Taverne] tchat', e));
  [['tm-saisie-a', 'tm-envoi-a'], ['tm-saisie-j', 'tm-envoi-j']].forEach(([s, b]) => {
    const envoyerMsg = async () => {
      const texte = $(s).value.replace(/\s+/g, ' ').trim().slice(0, 200);
      if (!texte) return;
      if (Date.now() - dernierEnvoi < 3000) { info('Doucement : un message toutes les 3 secondes.'); return; }
      dernierEnvoi = Date.now(); $(s).value = '';
      try { await addDoc(collection(db, 'tchat'), { uid, nom: TM.nom, texte, t: serverTimestamp() }); }
      catch (e) { console.warn('[Taverne] message', e); info('Message non envoyé.'); }
    };
    $(b).onclick = envoyerMsg;
    $(s).addEventListener('keydown', e => { e.stopPropagation(); if (e.key === 'Enter') envoyerMsg(); });
  });
  $('tm-tchat').onclick = () => {
    const p = $('tm-panneau'), ouvert = p.style.display === 'block';
    p.style.display = ouvert ? 'none' : 'block';
    if (!ouvert) { nonLus = 0; $('tm-tchat').textContent = '💬 Tchat'; $('tm-menu').textContent = '☰ Menu'; const f = $('tm-fil-j'); f.scrollTop = f.scrollHeight; $('tm-saisie-j').focus(); }
  };
}

// ===================================================================================
// Connexion
// ===================================================================================
async function entrer(u) {
  if (jeuLance || dansLobby || I.actif) return;
  $('tm-google').disabled = true;
  try {
    await chargerSauvegarde(u); uid = u.uid; identite(u);
    const texte = jetonTwitch ? await finirLienTwitch(u) : '';
    afficherLobby(texte);
  }
  catch (e) {
    console.error(e);
    msg(e && e.message === 'délai' ? 'Le serveur met trop de temps à répondre. Clique le bouton pour réessayer.' : 'Impossible de charger ta sauvegarde. Vérifie ta connexion et réessaie.');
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
  if (H.code) fermerSalon();
  if (I.actif) envoyerHote({ t: 'bye' });
  await envoyer();
  await signOut(auth);
  for (const c of B.cles()) B.suppr(c);
  location.reload();
};
</script>
"""

# ---------------------------------------------------------------------------
# Compactage (esbuild). Les trois jeux sont rangés en texte dans « const HTML = {...} » :
# chacun est compacté à part.
# ---------------------------------------------------------------------------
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
    return (j.replace('</', '<\\/').replace('<!--', '<\\!--').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029'))

def compacter_jeu(code, outil):
    debut = code.index('const HTML = {')
    i = debut + len('const HTML = {')
    morceaux = []
    while True:
        m = re.compile(r'\s*([a-z]+)\s*:\s*').match(code, i)
        if not m:
            break
        texte, i = lire_chaine_js(code, m.end())
        texte = re.sub(r'<script>(.*?)</script>', lambda s: '<script>' + esbuild(s.group(1), outil) + '</script>', texte, flags=re.S)
        morceaux.append((m.group(1), texte))
        m2 = re.compile(r'\s*(,|\})').match(code, i)
        i = m2.end()
        if m2.group(1) == '}':
            break
    code = code[:debut] + 'const HTML = {' + ', '.join('%s: %s' % (k, ecrire_chaine_js(v)) for k, v in morceaux) + '}' + code[i:]
    return esbuild(code, outil)


def construire(source, cible, version, compacter=True):
    html = open(source, encoding='utf-8').read()

    def remplacer(ancien, nouveau, texte):
        n = texte.count(ancien)
        if n != 1:
            sys.exit('Repère introuvable ou en double (%d fois) : %r\nLe fichier OBS a changé à cet endroit : il faut adapter construire_site.py.' % (n, ancien[:70]))
        return texte.replace(ancien, nouveau)

    injecte = INJECTE.replace('__IPS__', str(IPS_STREAM))
    injecte_js = injecte.replace('\\', '\\\\').replace("'", "\\'").replace('\n', '\\n').replace('</', '<\\/')

    # en tout premier dans la page
    html = remplacer('<meta charset="utf-8">', '<meta charset="utf-8">\n<script>\n' + injecte + '\n</script>', html)
    html = re.sub(r'<title>.*?</title>', '<title>Taverne des Héros</title>', html, count=1)
    # icône de l'onglet : la même chope que le site de classement
    html = html.replace('<title>Taverne des Héros</title>', '<title>Taverne des Héros</title>\n<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\' viewBox=\'0 0 100 100\'%3E%3Ctext y=\'.9em\' font-size=\'90\'%3E🍺%3C/text%3E%3C/svg%3E">', 1)
    # 1) pas de taverne-cle.js ; le script du jeu attend la connexion pour démarrer
    html = remplacer('<script src="taverne-cle.js"></script>   <!-- ta clé Twitch (facultatif) -->\n<script>',
                     '<script type="text/plain" id="taverne-jeu">', html)
    # en tout premier dans chacun des trois jeux
    html = remplacer('f.srcdoc = HTML[id];',
                     "f.srcdoc = HTML[id].replace('<head>', '<head><script>window.__jeu = \"' + id + '\";<\\/script><script>' + '" + injecte_js + "' + '<\\/script>');", html)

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

    page = (PAGE.replace('__ADMIN__', ADMIN_UID).replace('__TWITCH__', TWITCH_CLIENT_ID).replace('__SDK__', SDK).replace('__CONFIG__', FIREBASE_CONFIG)
                .replace('__CLES__', CLES_SYNCHRO.replace('/', '\\/')).replace('__VERSION__', version))
    k = html.rindex('</body>')
    html = html[:k] + page + html[k:]
    for secret in ('taverne-cle.js"></script>', 'discord.com/api/webhooks/', 'discordapp.com/api/webhooks/'):
        if secret in html:
            sys.exit('Sécurité : « %s » trouvé dans la page, arrêt.' % secret)
    open(cible, 'w', encoding='utf-8').write(html)
    print('OK :', cible, '(version', version + ')')


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a != '--clair']
    if len(args) == 1:
        m = re.search(r'(\d+\.\d+(?:\.\d+)?)\.html$', args[0])
        if not m:
            sys.exit('Version introuvable dans le nom du fichier.\n' + __doc__)
        args += ['jouer.html', m.group(1)]
    if len(args) != 3:
        sys.exit(__doc__)
    construire(args[0], args[1], args[2], compacter='--clair' not in sys.argv)
