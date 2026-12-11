// Taverne des Héros : changement de saison automatique (fabriqué par construire_site.py, site 1.4).
// Lancé chaque nuit par GitHub (.github/workflows/saison.yml). Ne change rien tant que le mois n'a pas changé.
import admin from 'firebase-admin';
if (!process.env.FIREBASE_CLE) { console.error('Secret FIREBASE_CLE manquant (Settings → Secrets and variables → Actions).'); process.exit(1); }
admin.initializeApp({ credential: admin.credential.cert(JSON.parse(process.env.FIREBASE_CLE)) });
const db = admin.firestore();
const COMPTEURS = ['bossVictoires', 'battleVictoires', 'bataille_victoires_ganollum'];   // rangés par pseudo affiché
const COMMUNES = ['taverneSaisonDebut', 'taverneSaisonsPassees', 'taverneExploits', 'taverne-calinette-file', 'battleEchelleXp'];
const ID_OK = l => /^[a-z0-9_]{1,30}$/.test(l);
// toutes les données du jeu → { heros: { login: {...} }, commun: {...} }
function decouper(get) {
  const J = k => { try { return JSON.parse(get(k) || 'null'); } catch (e) { return null; } };
  const profils = J('battleProfils') || {}, heros = {}, parNom = {}, orphelins = {};
  const h = l => heros[l] || (heros[l] = {});
  for (const l in profils) { if (!ID_OK(l)) continue; h(l).profil = profils[l]; parNom[String((profils[l] && profils[l].nom) || l).toLowerCase()] = l; }
  const proprio = k => profils[k] && ID_OK(k) ? k : (parNom[String(k).toLowerCase()] || String(k).toLowerCase());
  for (const c of COMPTEURS) {
    const o = J(c) || {};
    for (const k in o) { const l = proprio(k); const x = ID_OK(l) ? h(l) : orphelins; (x[c] = x[c] || {})[k] = o[k]; }
  }
  const sp = J('taverneSaisonPoints');
  if (sp && sp.parLogin) for (const l in sp.parLogin) { if (ID_OK(l)) h(l).saison = sp.parLogin[l]; else (orphelins.saison = orphelins.saison || {})[l] = sp.parLogin[l]; }
  const commun = {};
  for (const k of COMMUNES) { const v = get(k); if (v != null) commun[k] = v; }
  if (sp) { const { parLogin, ...reste } = sp; commun.saisonPoints = reste; }
  if (Object.keys(orphelins).length) commun.orphelins = orphelins;
  return { heros, commun };
}
// l'inverse : { heros, commun } → les clés habituelles du jeu
function recomposer(T, set) {
  const profils = {}, cpt = {}, parLogin = {}, orph = (T.commun && T.commun.orphelins) || {};
  for (const c of COMPTEURS) cpt[c] = Object.assign({}, orph[c] || {});
  Object.assign(parLogin, orph.saison || {});
  for (const l in T.heros) {
    const x = T.heros[l] || {};
    if (x.profil) profils[l] = x.profil;
    for (const c of COMPTEURS) Object.assign(cpt[c], x[c] || {});
    if (x.saison) parLogin[l] = x.saison;
  }
  set('battleProfils', JSON.stringify(profils));
  for (const c of COMPTEURS) set(c, JSON.stringify(cpt[c]));
  const C = T.commun || {};
  if (C.saisonPoints) set('taverneSaisonPoints', JSON.stringify(Object.assign({}, C.saisonPoints, { parLogin })));
  for (const k of COMMUNES) if (C[k] != null) set(k, C[k]);
}

// --- les données de Firebase, présentées au code du jeu comme sa mémoire habituelle ---
const hs = await db.collection('heros').get(), cs = await db.doc('taverne/commun').get();
const T = { heros: {}, commun: {} }, stocke = {};
hs.forEach(d => { stocke[d.id] = d.data().json; try { T.heros[d.id] = JSON.parse(d.data().json || '{}'); } catch (e) {} });
if (cs.exists) try { T.commun = JSON.parse(cs.data().json || '{}'); } catch (e) {}
const M = {}; recomposer(T, (k, v) => { M[k] = v; });
const avant = JSON.stringify(M);
const localStorage = { getItem: k => (k in M ? M[k] : null), setItem: (k, v) => { M[k] = String(v); }, removeItem: k => { delete M[k]; } };
const exploits = [];
const window = { noterExploit: texte => {
  let liste = []; try { liste = JSON.parse(localStorage.getItem('taverneExploits') || '[]'); } catch (e) {}
  liste.unshift({ t: Date.now(), txt: String(texte).slice(0, 300) }); exploits.push(texte);
  localStorage.setItem('taverneExploits', JSON.stringify(liste.slice(0, 30)));
} };
const CONFIG = { CHAINE: 'ganollum' };
// --- le code de fin de saison du jeu, repris tel quel ---
const JEU = new Function('localStorage', 'window', 'CONFIG', "const SAISON_UNE = '2026-11';\nconst moisDe = d => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0');\nconst lireJ = (k, def) => { try { const v = JSON.parse(localStorage.getItem(k)); return v == null ? def : v; } catch (e) { return def; } };\nconst ecrireJ = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} };\nconst xpTotale = h => Object.values(h.classes || {}).reduce((a, b) => a + (+b || 0), 0);\nfunction totauxHeros() {\n  const lire = k => { try { return JSON.parse(localStorage.getItem(k) || '{}'); } catch (e) { return {}; } };\n  const profils = lire('battleProfils'), parNom = {}, heros = {};\n  for (const login in profils) {\n    const p = profils[login];\n    heros[login] = { login, nom: p.nom || login, classes: p.xp || {}, bataille: 0, donjon: 0, arene: 0, or: p.or || 0, cuivre: p.cuivre || 0, equip: p.equip || {}, bijouxHero: p.bijouxHero || {}, spe: p.spe || {}, honneur: p.honneur || 0, equipArene: p.equipArene || {}, maitre: p.maitre || {},\n                     cote: p.cote, coteMatchs: p.coteMatchs || 0, coteV: p.coteV || 0, coteD: p.coteD || 0, cotePic: p.cotePic,   // \u265f cote d'Ar\u00e8ne (Elo)\n                     coteBat: p.coteBat, coteBatMatchs: p.coteBatMatchs || 0, coteBatV: p.coteBatV || 0, coteBatPic: p.coteBatPic };   // \u265f cote Bataille (Elo, v10.46)\n    parNom[(p.nom || login).toLowerCase()] = login;\n  }\n  const ajouter = (cle, nomOuLogin, n, parLogin) => {\n    let login = parLogin ? nomOuLogin : (parNom[String(nomOuLogin).toLowerCase()] || String(nomOuLogin).toLowerCase());\n    if (String(login).startsWith('bot_')) return;\n    if (!heros[login]) heros[login] = { login, nom: nomOuLogin, classes: {}, bataille: 0, donjon: 0, arene: 0 };\n    heros[login][cle] += n;\n  };\n  for (const [l, v] of Object.entries(lire('bataille_victoires_' + CONFIG.CHAINE))) ajouter('bataille', l, v, true);\n  for (const [n, v] of Object.entries(lire('bossVictoires'))) ajouter('donjon', n, v);\n  for (const [n, v] of Object.entries(lire('battleVictoires'))) ajouter('arene', n, v);\n  return Object.values(heros);\n}\nfunction photoSaison(mois) {   // les totaux de tout le monde \u00e0 cet instant\n  const P = { mois, t: Date.now(), xp: {}, bataille: {}, arene: {} };   // (v10.82) plus les boss du Donjon : il n'a pas de saison\n  for (const h of totauxHeros()) { P.xp[h.login] = xpTotale(h); P.bataille[h.login] = h.bataille; P.arene[h.login] = h.arene; }\n  return P;\n}\nfunction gainsSaison(debut, points) {   // ce que chacun a fait depuis le d\u00e9but de la saison\n  const res = [];\n  for (const h of totauxHeros()) {\n    const g = { login: h.login, nom: h.nom,\n      bataille: Math.max(0, h.bataille - (debut.bataille[h.login] || 0)),\n      arene: Math.max(0, h.arene - (debut.arene[h.login] || 0)),\n      points: (points.parLogin[h.login] || {}).points || 0,\n      coteBat: h.coteBatMatchs ? h.coteBat : null, coteBatMatchs: h.coteBatMatchs || 0, coteBatV: h.coteBatV || 0,\n      cote: h.coteMatchs ? h.cote : null, coteMatchs: h.coteMatchs || 0 };\n    if (g.bataille || g.arene || g.points || g.coteBatMatchs || g.coteMatchs) res.push(g);\n  }\n  for (const [login, p] of Object.entries(points.parLogin)) if (!res.some(g => g.login === login) && p.points)   // a d\u00e9pens\u00e9 des points sans jouer\n    res.push({ login, nom: p.nom, bataille: 0, arene: 0, points: p.points, coteBat: null, coteBatMatchs: 0, coteBatV: 0, cote: null, coteMatchs: 0 });\n  return res;\n}\nconst partiesSaison = g => (g.coteBatMatchs || 0) + (g.coteMatchs || 0);\nfunction championsSaison(g) {\n  const meilleur = (filtre, val, depart) => { const l = g.filter(filtre).sort((a, b) => val(b) - val(a) || partiesSaison(b) - partiesSaison(a)); return l.length ? [l[0].nom, val(l[0])] : null; };\n  return { bataille: meilleur(x => x.coteBatMatchs > 0, x => x.coteBat), arene: meilleur(x => x.coteMatchs > 0, x => x.cote),\n           points: meilleur(x => x.points > 0, x => x.points) };\n}\nfunction numSaison(mois) {   // mois 'AAAA-MM' (sans : le mois en cours)\n  const d = new Date(), [a, m] = (mois || d.getFullYear() + '-' + (d.getMonth() + 1)).split('-').map(Number), [a1, m1] = SAISON_UNE.split('-').map(Number);\n  return Math.max(1, (a - a1) * 12 + (m - m1) + 1);\n}\nconst moisSeul = mois => { const [a, m] = mois.split('-').map(Number); return new Date(a, m - 1, 1).toLocaleDateString('fr-FR', { month: 'long' }); };\nfunction wipeArene(moisFini) {\n  let pr = {}; try { pr = JSON.parse(localStorage.getItem('battleProfils') || '{}'); } catch (e) { return; }\n  const avant = {}; let n = 0;\n  for (const [login, p] of Object.entries(pr)) {\n    if (!p || (!p.honneur && !(p.equipArene && Object.keys(p.equipArene).length) && !p.coteMatchs)) continue;\n    avant[login] = { honneur: p.honneur || 0, equipArene: p.equipArene || {}, cote: p.cote, coteMatchs: p.coteMatchs, coteV: p.coteV, coteD: p.coteD, cotePic: p.cotePic };\n    p.honneur = 0; p.equipArene = {}; n++;\n    for (const k of ['cote', 'coteMatchs', 'coteV', 'coteD', 'cotePic']) delete p[k];   // \u265f la cote repart \u00e0 1500\n  }\n  if (!n) return;\n  // \u265f les meilleures cotes de la saison finie entrent au palmar\u00e8s (les 10 premiers, avec au moins un combat)\n  const cotes = Object.entries(avant).filter(([, a]) => a.coteMatchs > 0).map(([login, a]) => [(pr[login] || {}).nom || login, a.cote, a.coteV || 0, a.coteD || 0]).sort((x, y) => y[1] - x[1]).slice(0, 10);\n  const passees = lireJ('taverneSaisonsPassees', []);\n  if (passees[0] && passees[0].mois === moisFini) { passees[0].cote = cotes; ecrireJ('taverneSaisonsPassees', passees); }\n  ecrireJ('taverneAreneAvantWipe', { mois: moisFini, t: Date.now(), profils: avant });\n  try { localStorage.setItem('battleProfils', JSON.stringify(pr)); } catch (e) {}\n  try { window.noterExploit('\ud83c\udfdf Saison ' + numSaison() + ' : l\\'Ar\u00e8ne repart \u00e0 z\u00e9ro ! Points d\\'honneur et sets d\\'ar\u00e8ne remis \u00e0 z\u00e9ro, tout le monde repart gladiateur d\u00e9butant !'); } catch (e) {}\n}\nfunction wipeCoteBataille(moisFini) {\n  let pr = {}; try { pr = JSON.parse(localStorage.getItem('battleProfils') || '{}'); } catch (e) { return; }\n  const avant = {};\n  for (const [login, p] of Object.entries(pr)) {\n    if (!p || !p.coteBatMatchs) continue;\n    avant[login] = { coteBat: p.coteBat, coteBatMatchs: p.coteBatMatchs, coteBatV: p.coteBatV, coteBatPic: p.coteBatPic };\n    for (const k of ['coteBat', 'coteBatMatchs', 'coteBatV', 'coteBatPic']) delete p[k];\n  }\n  if (!Object.keys(avant).length) return;\n  const cotes = Object.entries(avant).map(([login, a]) => [(pr[login] || {}).nom || login, a.coteBat, a.coteBatV || 0, a.coteBatMatchs || 0]).sort((x, y) => y[1] - x[1]).slice(0, 10);\n  const passees = lireJ('taverneSaisonsPassees', []);\n  if (passees[0] && passees[0].mois === moisFini) { passees[0].coteBat = cotes; ecrireJ('taverneSaisonsPassees', passees); }\n  ecrireJ('taverneBatailleAvantWipe', { mois: moisFini, t: Date.now(), profils: avant });\n  try { localStorage.setItem('battleProfils', JSON.stringify(pr)); } catch (e) {}\n}\nfunction verifierSaison() {\n  const mois = moisDe(new Date());\n  let debut = lireJ('taverneSaisonDebut', null), points = lireJ('taverneSaisonPoints', null);\n  if (!points || (debut && points.mois !== debut.mois)) points = { mois: debut ? debut.mois : mois, parLogin: {} };\n  if (debut && debut.mois !== mois) {   // le mois a chang\u00e9 : on cl\u00f4t la saison pr\u00e9c\u00e9dente\n    const g = gainsSaison(debut, points), C = championsSaison(g);   // (avant les remises \u00e0 1500 : les cotes sont celles du mois fini)\n    const passees = lireJ('taverneSaisonsPassees', []);\n    passees.unshift({ v: 2, mois: debut.mois, debut: debut.t,\n      heros: g.sort((a, b) => partiesSaison(b) - partiesSaison(a)).slice(0, 300),   // tout le monde du mois (300 premiers)\n      champions: C });\n    ecrireJ('taverneSaisonsPassees', passees.slice(0, 36));\n    wipeArene(debut.mois);           // \ud83c\udfdf nouvelle saison d'Ar\u00e8ne : honneur, sets d'ar\u00e8ne et cote remis \u00e0 z\u00e9ro (le Donjon garde tout)\n    wipeCoteBataille(debut.mois);    // \u2694 la cote Bataille repart \u00e0 1500 (les 10 meilleures vont au palmar\u00e8s)\n    const l = [C.bataille && '\u2694 **' + C.bataille[0] + '** roi de la Bataille (' + C.bataille[1] + ')', C.arene && '\ud83c\udfdf **' + C.arene[0] + '** champion de l\\'Ar\u00e8ne (' + C.arene[1] + ')'].filter(Boolean);\n    if (l.length) window.noterExploit('\ud83c\udfc6 Saison ' + numSaison(debut.mois) + ' (' + moisSeul(debut.mois) + ') : ' + l.join(', ') + ' !');\n    debut = null;\n  }\n  if (!debut) { debut = photoSaison(mois); ecrireJ('taverneSaisonDebut', debut); points = { mois, parLogin: {} }; }\n  else {   // apr\u00e8s un reset (XP ou scores), le point de d\u00e9part redescend pour que les nouveaux gains comptent tout de suite\n    let change = false;\n    for (const h of totauxHeros()) for (const [cle, v] of [['xp', xpTotale(h)], ['bataille', h.bataille], ['arene', h.arene]])\n      if (debut[cle] && (debut[cle][h.login] || 0) > v) { debut[cle][h.login] = v; change = true; }\n    if (change) ecrireJ('taverneSaisonDebut', debut);\n  }\n  ecrireJ('taverneSaisonPoints', points);\n  return { debut, points };\n}" + '\nreturn { verifierSaison, lireJ };');
const J = JEU(localStorage, window, CONFIG);
const moisAvant = (J.lireJ('taverneSaisonDebut', null) || {}).mois || '(aucune)';
J.verifierSaison();
const moisApres = (J.lireJ('taverneSaisonDebut', null) || {}).mois;
if (JSON.stringify(M) === avant) { console.log('Saison ' + moisApres + ' : rien à faire.'); process.exit(0); }
// --- on renvoie ce qui a changé ---
const T2 = decouper(k => (k in M ? M[k] : null)), b = db.batch(), maintenant = admin.firestore.FieldValue.serverTimestamp();
let n = 0;
if (moisApres !== moisAvant) {   // copie de sécurité de toute la Taverne juste avant la fin de saison
  b.set(db.doc('sauvegardes/saison-' + moisAvant), { json: avant.length < 900000 ? avant : '(trop gros)', t: maintenant });
}
for (const l in T2.heros) {
  const j = JSON.stringify(T2.heros[l]);
  if (j === stocke[l]) continue;
  b.set(db.doc('heros/' + l), { nom: String((T2.heros[l].profil && T2.heros[l].profil.nom) || l).slice(0, 40), json: j, maj: maintenant, par: 'robot-saison' }); n++;
}
b.set(db.doc('taverne/commun'), { json: JSON.stringify(T2.commun), maj: maintenant });
await b.commit();
console.log(moisApres !== moisAvant ? 'Nouvelle saison ' + moisApres + ' (fin de ' + moisAvant + ') : ' + n + ' héros mis à jour.' : 'Point de départ de la saison ajusté : ' + n + ' héros.');
for (const e of exploits) console.log('  ' + e);
