/* 坦克大战 · 12 车型 2D 矢量外观与靶场木桩绘制 */
window.TankHulls2D = (function(){
'use strict';
var TAU = Math.PI * 2;
function clamp(v, a, b){ return v < a ? a : (v > b ? b : v); }
function num(v, d){ var n = Number(v); return isFinite(n) ? n : (d || 0); }
function hexA(hex, a){
  var h = String(hex || '#ffffff').replace('#', '');
  if (h.length === 3) h = h[0]+h[0]+h[1]+h[1]+h[2]+h[2];
  var v = parseInt(h, 16);
  if (!isFinite(v)) return 'rgba(255,255,255,' + a + ')';
  return 'rgba(' + ((v>>16)&255) + ',' + ((v>>8)&255) + ',' + (v&255) + ',' + a + ')';
}
function tone(hex, f){
  var h = String(hex || '#888888').replace('#', '');
  if (h.length === 3) h = h[0]+h[0]+h[1]+h[1]+h[2]+h[2];
  var v = parseInt(h, 16);
  if (!isFinite(v)) return hex;
  var r = (v>>16)&255, g = (v>>8)&255, b = v&255;
  var mix = function(c){ return clamp(Math.round(f >= 0 ? c + (255 - c) * f : c * (1 + f)), 0, 255); };
  return 'rgb(' + mix(r) + ',' + mix(g) + ',' + mix(b) + ')';
}
function roundRect(g, x, y, w, h, r){
  r = Math.min(r || 0, Math.abs(w)/2, Math.abs(h)/2);
  g.beginPath(); g.moveTo(x+r, y); g.arcTo(x+w, y, x+w, y+h, r);
  g.arcTo(x+w, y+h, x, y+h, r); g.arcTo(x, y+h, x, y, r); g.arcTo(x, y, x+w, y, r); g.closePath();
}
/* ---------- 12 车型矢量外观：预览与局内共用同一套画法 ---------- */
function colA(c, a){
  c = String(c == null ? '#fff' : c);
  if (c.charAt(0) === '#') return hexA(c, a);
  var m = /rgba?\((\d+)\s*,\s*(\d+)\s*,\s*(\d+)/.exec(c);
  return m ? 'rgba(' + m[1] + ',' + m[2] + ',' + m[3] + ',' + a + ')' : 'rgba(255,255,255,' + a + ')';
}
function hueShift(hex, deg){
  var h = String(hex || '#9fb3c8').replace('#', '');
  if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
  var r = parseInt(h.slice(0, 2), 16) / 255, g = parseInt(h.slice(2, 4), 16) / 255, b = parseInt(h.slice(4, 6), 16) / 255;
  if (!isFinite(r) || !isFinite(g) || !isFinite(b)) return hex || '#9fb3c8';
  var mx = Math.max(r, g, b), mn = Math.min(r, g, b), l = (mx + mn) / 2;
  var s = mx === mn ? 0 : (l > 0.5 ? (mx - mn) / (2 - mx - mn) : (mx - mn) / (mx + mn));
  var hh = 0;
  if (mx !== mn) {
    hh = mx === r ? ((g - b) / (mx - mn) + (g < b ? 6 : 0)) : (mx === g ? ((b - r) / (mx - mn) + 2) : ((r - g) / (mx - mn) + 4));
    hh *= 60;
  }
  hh = ((hh + deg) % 360 + 360) % 360;
  function f(n){ var k = (n + hh / 30) % 12; return Math.round(255 * (l - s * Math.min(l, 1 - l) * Math.max(-1, Math.min(k - 3, Math.min(9 - k, 1))))); }
  return '#' + [f(0), f(8), f(4)].map(function(x){ return ('0' + x.toString(16)).slice(-2); }).join('');
}
function artP(g, pts, fill, stroke, lw){
  g.beginPath();
  for (var i = 0; i < pts.length; i++){ if (i) g.lineTo(pts[i][0], pts[i][1]); else g.moveTo(pts[i][0], pts[i][1]); }
  g.closePath();
  if (fill){ g.fillStyle = fill; g.fill(); }
  if (stroke){ g.strokeStyle = stroke; g.lineWidth = lw || 1; g.stroke(); }
}
function artC(g, x, y, r, fill, stroke, lw){
  g.beginPath(); g.arc(x, y, r, 0, TAU);
  if (fill){ g.fillStyle = fill; g.fill(); }
  if (stroke){ g.strokeStyle = stroke; g.lineWidth = lw || 1; g.stroke(); }
}
function artE(g, x, y, rx, ry, fill, stroke, lw, rot){
  g.beginPath(); g.ellipse(x, y, rx, ry, rot || 0, 0, TAU);
  if (fill){ g.fillStyle = fill; g.fill(); }
  if (stroke){ g.strokeStyle = stroke; g.lineWidth = lw || 1; g.stroke(); }
}
function artR(g, x, y, w, h, r, fill, stroke, lw){
  roundRect(g, x, y, w, h, r || 0);
  if (fill){ g.fillStyle = fill; g.fill(); }
  if (stroke){ g.strokeStyle = stroke; g.lineWidth = lw || 1; g.stroke(); }
}
function artL(g, pts, color, lw, cap){
  g.beginPath();
  for (var i = 0; i < pts.length; i++){ if (i) g.lineTo(pts[i][0], pts[i][1]); else g.moveTo(pts[i][0], pts[i][1]); }
  g.strokeStyle = color; g.lineWidth = lw || 1; g.lineCap = cap || 'round'; g.stroke();
}
function artGlow(g, color, r){
  var gl = g.createRadialGradient(0, 0, 2, 0, 0, r || 25);
  gl.addColorStop(0, colA(color, 0.34));
  gl.addColorStop(1, colA(color, 0));
  g.fillStyle = gl;
  g.beginPath(); g.arc(0, 0, r || 25, 0, TAU); g.fill();
}
function artPal(tk, skin){
  var base = (tk && tk.color) || (skin && skin.color) || '#9fb3c8';
  return {
    base: base, hi: tone(base, 0.52), lo: tone(base, -0.34), deep: tone(base, -0.68),
    steel: '#d3deec', steelMid: '#8ea3ba', dark: '#0b121d',
    team: (tk && tk.team === 0) ? '#ffb84d' : (tk && tk.team === 1) ? '#4db8ff' : '#a8f0ff',
    white: 'rgba(255,255,255,.62)'
  };
}
/* 12 种车型的专属矢量炮塔/车体。坐标：+x 朝前（炮口方向），单位≈世界像素；绘制在 72×72 精灵内。 */
var ARMOR_ART = {
  '游骑': {
    color: '#5ee6a8', ring: 21,
    hull: function(g, tk){
      var p = artPal(tk, this);
      artGlow(g, p.base, 24);
      artR(g, -22, -10, 10, 6.5, 2.5, p.dark, 'rgba(160,190,220,.4)', 1);
      artR(g, -22, 3.5, 10, 6.5, 2.5, p.dark, 'rgba(160,190,220,.4)', 1);
      artL(g, [[-19, -6.7], [-13, -6.7]], p.hi, 2);
      artL(g, [[-19, 6.7], [-13, 6.7]], p.hi, 2);
      artP(g, [[21, 0], [9, -9.5], [-8, -11], [-16, -7], [-18, 0], [-16, 7], [-8, 11], [9, 9.5]], p.base, colA(p.deep, .9), 1.6);
      artP(g, [[17, 0], [8, -7.3], [-6, -8.4], [-12, -5.4], [-13, 0], [-12, 5.4], [-6, 8.4], [8, 7.3]], p.hi, null);
      artP(g, [[13, 0], [6, -5.1], [-5, -5.9], [-9, -5.6], [-9, 5.6], [-5, 5.9], [6, 5.1]], p.lo, null);
      artR(g, 9, -2.2, 8, 4.4, 2, p.team, colA('#000', .35), 1);
      artL(g, [[-14, -8.4], [6, -7.4]], p.white, 1.1);
      artC(g, -9, 0, 2, p.deep, colA(p.hi, .8), 1);
      artP(g, [[0, -11], [7, -14.5], [-1, -12]], p.steelMid, colA(p.deep, .8), 1);
      artP(g, [[0, 11], [7, 14.5], [-1, 12]], p.steelMid, colA(p.deep, .8), 1);
    },
    gun: function(g, tk){
      var p = artPal(tk, this);
      artR(g, 4, -1.8, 27, 3.6, 1.8, p.dark, colA(p.steel, .5), 1);
      artR(g, 13, -2.3, 13, 2, 1, p.steel, null);
      artR(g, 28, -2.6, 5, 5.2, 1.6, p.base, colA(p.deep, .85), 1);
      artC(g, 0, 0, 8.4, p.base, colA(p.deep, .9), 1.6);
      artC(g, 0, 0, 5.2, p.hi, null);
      artC(g, -1.8, -2.2, 2, p.white, null);
      artL(g, [[-8.4, 0], [8.4, 0]], colA(p.team, .9), 1.4);
      g.fillStyle = p.team; g.fillRect(30, -1.2, 2.4, 2.4);
    }
  },
  '铁卫': {
    color: '#93a8c6', ring: 23,
    hull: function(g, tk){
      var p = artPal(tk, this);
      artGlow(g, p.base, 26);
      artR(g, -16, -16, 27, 5.4, 2.6, p.dark, 'rgba(160,190,220,.42)', 1);
      artR(g, -16, 10.6, 27, 5.4, 2.6, p.dark, 'rgba(160,190,220,.42)', 1);
      for (var i = -13; i <= 8; i += 5) { artL(g, [[i, -15.2], [i, -11.4]], colA(p.steel, .55), 1.2); artL(g, [[i, 11.4], [i, 15.2]], colA(p.steel, .55), 1.2); }
      artP(g, [[-18, -9.5], [8, -14], [20, -8.5], [20, 8.5], [8, 14], [-18, 9.5], [-21, 0]], p.base, colA(p.deep, .92), 1.8);
      artP(g, [[11, -9], [19.5, -6.4], [19.5, 6.4], [11, 9]], p.steelMid, colA(p.deep, .8), 1.2);
      artP(g, [[-14, -7], [6, -10], [11, -4.5], [-9, -4.8]], p.hi, null);
      artP(g, [[-14, 7], [6, 10], [11, 4.5], [-9, 4.8]], p.lo, null);
      artR(g, -19, -3.2, 5, 6.4, 2, p.team, colA('#000', .35), 1);
      artC(g, 13, -6, 1.5, p.steel, colA(p.deep, .7), .8);
      artC(g, 13, 6, 1.5, p.steel, colA(p.deep, .7), .8);
      artC(g, 16.6, 0, 1.9, p.steel, colA(p.deep, .7), .8);
      artL(g, [[-12, -8.2], [5, -10]], p.white, 1);
    },
    gun: function(g, tk){
      var p = artPal(tk, this);
      artR(g, 3, -7.4, 10, 14.8, 3.4, p.steelMid, colA(p.deep, .85), 1.4);
      artC(g, 0, 0, 10.6, p.base, colA(p.deep, .95), 1.8);
      artC(g, 0, 0, 6.6, p.hi, null);
      artC(g, -1, -1.6, 2.2, p.white, null);
      artR(g, 10, -4.3, 15, 8.6, 3, p.dark, colA(p.deep, .8), 1.2);
      artR(g, 12, -3.2, 10.5, 6.4, 2.4, p.steel, null);
      artR(g, 23.5, -5.4, 6, 10.8, 2.2, p.base, colA(p.deep, .85), 1.2);
      artL(g, [[26, -3], [26, 3]], p.deep, 1.5);
      artL(g, [[28.4, -2.4], [28.4, 2.4]], p.deep, 1.2);
      artL(g, [[-10, 0], [-3, 0]], colA(p.team, .9), 1.6);
    }
  },
  '双星': {
    color: '#ffd166', ring: 23,
    hull: function(g, tk){
      var p = artPal(tk, this);
      artGlow(g, p.base, 26);
      artR(g, -15, -18.5, 25, 7.4, 3.4, p.steelMid, colA(p.deep, .9), 1.3);
      artR(g, -15, 11.1, 25, 7.4, 3.4, p.steelMid, colA(p.deep, .9), 1.3);
      for (var i = -11; i <= 5; i += 4) { artL(g, [[i, -17.6], [i, -12]], colA(p.dark, .7), 1.2); artL(g, [[i, 12], [i, 17.6]], colA(p.dark, .7), 1.2); }
      artR(g, -17, -15, 5, 4.4, 1.8, p.team, null); artR(g, -17, 10.6, 5, 4.4, 1.8, p.team, null);
      artP(g, [[-18, -8], [12, -10.5], [20, -5.5], [20, 5.5], [12, 10.5], [-18, 8]], p.base, colA(p.deep, .92), 1.8);
      artP(g, [[-13, -6.4], [9, -7.8], [14, -4], [-8, -3.4]], p.hi, null);
      artP(g, [[-13, 6.4], [9, 7.8], [14, 4], [-8, 3.4]], p.lo, null);
      artP(g, [[-19, 0], [-10, -3.2], [-10, 3.2]], p.team, null);
      artC(g, -4, 0, 4.2, p.deep, colA(p.base, .8), 1.2);
      artP(g, [[-4, -3.8], [-2.2, -1.2], [-4, -2.1], [-5.8, -1.2]], p.hi, null);
      artP(g, [[-4, 3.8], [-2.2, 1.2], [-4, 2.1], [-5.8, 1.2]], p.hi, null);
      artL(g, [[-11, -7.6], [7, -8.8]], p.white, 1);
    },
    gun: function(g, tk){
      var p = artPal(tk, this);
      artR(g, -3, -10.6, 10, 21.2, 4.4, p.lo, colA(p.deep, .9), 1.5);
      for (var s = -1; s <= 1; s += 2) {
        artR(g, 5, s * 6.4 - 2.1, 23, 4.2, 2, p.dark, colA(p.steel, .45), 1);
        artR(g, 9, s * 6.4 - 1.7, 13, 2.2, 1.1, p.steel, null);
        artR(g, 27, s * 6.4 - 2.7, 5, 5.4, 1.8, p.base, colA(p.deep, .85), 1);
        artC(g, 0, s * 6.4, 5.6, p.base, colA(p.deep, .9), 1.5);
        artC(g, 0, s * 6.4, 3.2, p.hi, null);
        artC(g, -1.2, s * 6.4 - 1.4, 1.3, p.white, null);
      }
      artR(g, -2, -3.2, 9, 6.4, 2.4, p.steelMid, colA(p.deep, .8), 1.2);
      artL(g, [[1, 0], [6, 0]], p.team, 1.8);
    }
  },
  '苍鹰': {
    color: '#64b5ff', ring: 21,
    hull: function(g, tk){
      var p = artPal(tk, this);
      artGlow(g, p.base, 25);
      artP(g, [[-11, -11.5], [4, -15], [8, -12], [-8, -9]], p.steelMid, colA(p.deep, .85), 1.1);
      artP(g, [[-11, 11.5], [4, 15], [8, 12], [-8, 9]], p.steelMid, colA(p.deep, .85), 1.1);
      artL(g, [[-9, -10.6], [2, -13.6]], p.hi, 1.2);
      artL(g, [[-9, 10.6], [2, 13.6]], p.hi, 1.2);
      artP(g, [[23, 0], [12, -6.4], [2, -8.8], [-10, -7.6], [-19, -4], [-22, 0], [-19, 4], [-10, 7.6], [2, 8.8], [12, 6.4]], p.base, colA(p.deep, .92), 1.7);
      artP(g, [[19, 0], [11, -4.6], [1, -6], [-9, -5.2], [-15, -2.6], [-17, 0], [-15, 2.6], [-9, 5.2], [1, 6], [11, 4.6]], p.hi, null);
      artP(g, [[-4, -2.2], [12, -1.4], [13, 0], [12, 1.4], [-4, 2.2]], p.steel, null);
      artP(g, [[8, -1.2], [15, -0.8], [15, 0.8], [8, 1.2]], p.team, null);
      artC(g, -16, 0, 2.6, p.deep, colA(p.hi, .8), 1);
      artC(g, -16, 0, 1, p.team, null);
      artL(g, [[-12, -5.8], [6, -5.6]], p.white, 1);
    },
    gun: function(g, tk){
      var p = artPal(tk, this);
      artR(g, 4, -4.4, 29, 2.2, 1.1, p.dark, colA(p.steel, .45), .8);
      artR(g, 4, 2.2, 29, 2.2, 1.1, p.dark, colA(p.steel, .45), .8);
      artL(g, [[7, 0], [33, 0]], p.team, 1.6);
      artL(g, [[10, -1.6], [31, -1.6]], colA(p.hi, .8), .9);
      artL(g, [[10, 1.6], [31, 1.6]], colA(p.hi, .8), .9);
      artR(g, 29, -4.8, 4.6, 9.6, 2, p.base, colA(p.deep, .85), 1.2);
      artR(g, 31.5, -3.4, 2.8, 6.8, 1.4, p.deep, null);
      artR(g, -1, -7.4, 11, 4.2, 1.6, p.steelMid, colA(p.deep, .85), 1.1);
      artC(g, 6.6, -5.3, 1.7, p.team, colA(p.deep, .7), .8);
      artC(g, 0, 0, 6.9, p.base, colA(p.deep, .92), 1.6);
      artC(g, 0, 0, 4.2, p.hi, null);
      artP(g, [[-6.6, 0], [-2, -3.2], [-2, 3.2]], p.steel, colA(p.deep, .8), .9);
      artL(g, [[-6, 0], [-1, 0]], p.team, 1.4);
    }
  },
  '回声': {
    color: '#c792ea', ring: 22,
    hull: function(g, tk){
      var p = artPal(tk, this);
      artGlow(g, p.base, 26);
      artP(g, [[-16, 0], [-11, -11], [0, -14.5], [11, -11], [16, 0], [11, 11], [0, 14.5], [-11, 11]], p.base, colA(p.deep, .92), 1.8);
      artC(g, 0, 0, 11, p.lo, colA(p.hi, .55), 1.2);
      artC(g, 0, 0, 8, null, colA(p.hi, .7), 1.2);
      artC(g, 0, 0, 4.6, p.hi, null);
      artP(g, [[14, -6.4], [19, -3.4], [19, 3.4], [14, 6.4]], p.steel, colA(p.deep, .85), 1);
      artP(g, [[-10, -11.8], [-6, -16.4], [-1, -13.6], [-5, -10.6]], p.steelMid, colA(p.deep, .85), 1);
      artP(g, [[-10, 11.8], [-6, 16.4], [-1, 13.6], [-5, 10.6]], p.steelMid, colA(p.deep, .85), 1);
      artL(g, [[11, -7.8], [15.5, -4.8]], p.hi, 1.2);
      artL(g, [[11, 7.8], [15.5, 4.8]], p.hi, 1.2);
      artC(g, 15.6, 0, 1.8, p.team, null);
      artL(g, [[-13, -2.2], [-8, -2.2]], p.team, 1.8);
      artL(g, [[-13, 2.2], [-8, 2.2]], p.team, 1.8);
    },
    gun: function(g, tk){
      var p = artPal(tk, this);
      artR(g, 4, -6.6, 12, 13.2, 4, p.steelMid, colA(p.deep, .85), 1.3);
      artP(g, [[14, -8], [23, -10.5], [26, -6.4], [26, 6.4], [23, 10.5], [14, 8]], p.base, colA(p.deep, .92), 1.6);
      artE(g, 24.6, 0, 2.4, 6, p.deep, colA(p.hi, .7), 1);
      artP(g, [[7, -9], [17, -11.4], [19, -8.2], [9, -6.6]], p.base, colA(p.deep, .85), 1.1);
      artP(g, [[7, 9], [17, 11.4], [19, 8.2], [9, 6.6]], p.base, colA(p.deep, .85), 1.1);
      artC(g, 0, 0, 8.4, p.base, colA(p.deep, .92), 1.7);
      artC(g, 0, 0, 5.2, p.hi, null);
      artC(g, -1.6, -2, 1.8, p.white, null);
      artL(g, [[-5.6, 5.2], [4.8, -5.4]], colA(p.team, .9), 1.4);
    }
  },
  '白鲸': {
    color: '#ff8fb1', ring: 22,
    hull: function(g, tk){
      var p = artPal(tk, this);
      artGlow(g, p.base, 26);
      artP(g, [[-15, -3.4], [-23, -10.4], [-21, -1.6], [-25, 8.6], [-15, 3.6]], p.steelMid, colA(p.deep, .88), 1.2);
      artP(g, [[-1, -10], [8, -17], [13, -12], [4, -8]], p.base, colA(p.deep, .85), 1.2);
      artP(g, [[-1, 10], [8, 17], [13, 12], [4, 8]], p.base, colA(p.deep, .85), 1.2);
      artE(g, -1, 0, 17.4, 11.4, p.base, colA(p.deep, .92), 1.7);
      artE(g, 3, 0, 11, 7.4, p.hi, null);
      artE(g, 9, 0, 6.6, 5.2, p.lo, colA(p.deep, .45), 1.1);
      artP(g, [[10, -5.6], [17, -4.6], [17, 4.6], [10, 5.6]], p.steel, colA(p.deep, .8), 1);
      artR(g, -9, -2, 11, 4, 1.4, p.steel, null);
      artR(g, -4.5, -6.5, 2, 9, 1, p.steel, null);
      artL(g, [[-14, -4.6], [-8, -6.6]], p.white, 1.2);
      artC(g, -13.4, -5.8, 1.6, p.team, null);
      artC(g, -13.4, 5.8, 1.6, p.team, null);
      artC(g, 4, 0, 2, p.team, colA(p.deep, .5), .8);
    },
    gun: function(g, tk){
      var p = artPal(tk, this);
      for (var s = -1; s <= 1; s += 2) {
        artR(g, 4, s * 4.6 - 2.1, 17, 4.2, 2, p.steel, colA(p.deep, .85), 1);
        artC(g, 21.6, s * 4.6, 2.8, p.base, colA(p.deep, .85), 1.1);
        artC(g, 22.3, s * 4.6, 1.2, p.deep, null);
      }
      artR(g, -5, -2.2, 11, 4.4, 2, p.steel, colA(p.deep, .8), 1);
      artR(g, -1.8, -5.8, 3.6, 11.6, 1.6, p.steel, null);
      artC(g, 0, 0, 8.6, p.base, colA(p.deep, .92), 1.7);
      artC(g, 0, 0, 5.6, p.hi, null);
      artL(g, [[-3, 0], [3, 0]], p.steel, 1.6);
      artL(g, [[0, -3], [0, 3]], p.steel, 1.6);
      artC(g, -3.2, -3.4, 1.6, p.white, null);
    }
  },
  '蛛网': {
    color: '#a8e063', ring: 23,
    hull: function(g, tk){
      var p = artPal(tk, this);
      artGlow(g, p.base, 26);
      for (var s = -1; s <= 1; s += 2) {
        var legs = [[-8, s * 8, -14, s * 20, -19, s * 16], [0, s * 9, 3, s * 22, 9, s * 19], [8, s * 8, 15, s * 19, 19, s * 14]];
        for (var k = 0; k < legs.length; k++) {
          var l = legs[k];
          artL(g, [[l[0], l[1]], [l[2], l[3]], [l[4], l[5]]], p.dark, 3.4);
          artL(g, [[l[0], l[1]], [l[2], l[3]], [l[4], l[5]]], p.steelMid, 1.4);
          artC(g, l[2], l[3], 1.8, p.hi, colA(p.deep, .7), .8);
          artC(g, l[4], l[5], 1.5, p.base, colA(p.deep, .7), .8);
        }
      }
      artL(g, [[-11, -7], [-3, -15], [5, -9]], 'rgba(255,255,255,.34)', .9);
      artL(g, [[-11, 7], [-3, 15], [5, 9]], 'rgba(255,255,255,.34)', .9);
      artL(g, [[-14, 0], [0, -13], [14, 0], [0, 13], [-14, 0]], 'rgba(255,255,255,.22)', .8);
      artP(g, [[-13, 0], [-9, -8.6], [0, -10.6], [9, -8.6], [13, 0], [9, 8.6], [0, 10.6], [-9, 8.6]], p.base, colA(p.deep, .92), 1.6);
      artC(g, 0, 0, 6.4, p.lo, colA(p.hi, .6), 1.2);
      artC(g, 0, 0, 3.6, p.hi, null);
      artC(g, 10.4, 0, 1.8, p.team, null);
      for (var i = 0; i < 6; i++) { var a = i * TAU / 6; artC(g, Math.cos(a) * 8.2, Math.sin(a) * 8.2, 1.1, p.steel, null); }
    },
    gun: function(g, tk){
      var p = artPal(tk, this);
      for (var s = -1; s <= 1; s += 2) {
        artL(g, [[2, s * 2.6], [16, s * 5.8], [25, s * 3.4]], p.steelMid, 2.4);
        artL(g, [[2, s * 2.6], [16, s * 5.8], [25, s * 3.4]], p.hi, .9);
        artC(g, 25, s * 3.4, 2.1, p.base, colA(p.deep, .8), 1);
        artL(g, [[10, s * 4.6], [13, s * 10.8], [21, s * 8.6]], 'rgba(255,255,255,.35)', .8);
      }
      artR(g, 4, -2.4, 21, 4.8, 1.8, p.dark, colA(p.steel, .5), 1);
      artL(g, [[8, -1], [24, -1]], p.team, 1);
      artL(g, [[8, 1], [24, 1]], p.team, 1);
      artL(g, [[11, -2.4], [11, 2.4]], 'rgba(255,255,255,.45)', .8);
      artL(g, [[17, -2.4], [17, 2.4]], 'rgba(255,255,255,.45)', .8);
      artL(g, [[23, -2.4], [23, 2.4]], 'rgba(255,255,255,.45)', .8);
      artC(g, 0, 0, 8.8, p.base, colA(p.deep, .92), 1.7);
      artC(g, 0, 0, 5.8, p.lo, colA(p.hi, .6), 1.1);
      artC(g, 0, 0, 2.8, p.hi, null);
    }
  },
  '夜行': {
    color: '#8b8cff', ring: 20,
    hull: function(g, tk){
      var p = artPal(tk, this);
      artGlow(g, p.base, 24);
      artP(g, [[-4, -10], [-15, -18.6], [-18, -8.4], [-8, -6]], p.steelMid, colA(p.deep, .88), 1.1);
      artP(g, [[-4, 10], [-15, 18.6], [-18, 8.4], [-8, 6]], p.steelMid, colA(p.deep, .88), 1.1);
      artP(g, [[21, 0], [11, -6.4], [4, -10.6], [-8, -11.6], [-17, -5], [-20, 0], [-17, 5], [-8, 11.6], [4, 10.6], [11, 6.4]], p.base, colA(p.deep, .94), 1.7);
      artP(g, [[17, 0], [9, -4.6], [2, -7.6], [-7, -8.2], [-13, -3.6], [-15, 0], [-13, 3.6], [-7, 8.2], [2, 7.6], [9, 4.6]], p.lo, null);
      artP(g, [[8, -3.8], [16, -1.8], [17, 0], [16, 1.8], [8, 3.8]], p.hi, null);
      artP(g, [[7, -1.2], [15, 0], [7, 1.2]], p.team, null);
      artC(g, -11, 0, 3.2, p.steelMid, colA(p.deep, .85), 1);
      artC(g, -11, 0, 1.4, p.team, null);
      artL(g, [[-15, -7.4], [-7, -9.4]], p.white, 1);
      artL(g, [[12, -5.4], [16, -2.8]], p.white, .9);
      artL(g, [[12, 5.4], [16, 2.8]], p.white, .9);
      artC(g, 3, -9.6, 1.3, p.steel, null);
      artC(g, 3, 9.6, 1.3, p.steel, null);
    },
    gun: function(g, tk){
      var p = artPal(tk, this);
      for (var s = -1; s <= 1; s += 2) {
        artR(g, 5, s * 3.1 - 1.3, 21, 2.6, 1.3, p.dark, colA(p.steel, .45), .8);
        artR(g, 14, s * 3.1 - 1.8, 8, 1.7, .8, p.steel, null);
        artR(g, 24, s * 3.1 - 1.8, 3.6, 3.6, 1.2, p.base, colA(p.deep, .85), .9);
      }
      artP(g, [[-9, 0], [-4, -5.8], [5, -6.8], [9, -3.4], [9, 3.4], [5, 6.8], [-4, 5.8]], p.base, colA(p.deep, .92), 1.6);
      artP(g, [[-5, 0], [-1, -3.6], [5, -4], [6.6, 0], [5, 4], [-1, 3.6]], p.hi, null);
      artC(g, -2, -2.2, 1.7, p.team, null);
      artL(g, [[-6, 4.6], [-11, 11.6]], p.steelMid, 1.4);
      artC(g, -11.4, 12, 1.4, p.team, null);
      artL(g, [[-7, 0], [-1, 0]], colA(p.team, .8), 1.2);
    }
  },
  '雷鸣': {
    color: '#ff7a5c', ring: 25,
    hull: function(g, tk){
      var p = artPal(tk, this);
      artGlow(g, p.base, 28);
      artR(g, -17, -16.6, 34, 5.4, 2.6, p.dark, 'rgba(160,190,220,.42)', 1);
      artR(g, -17, 11.2, 34, 5.4, 2.6, p.dark, 'rgba(160,190,220,.42)', 1);
      for (var i = -14; i <= 12; i += 5.2) { artL(g, [[i, -15.8], [i, -11.8]], colA(p.steel, .5), 1.2); artL(g, [[i, 11.8], [i, 15.8]], colA(p.steel, .5), 1.2); }
      artR(g, -22, -8.4, 8, 5.2, 2.2, p.dark, colA(p.steel, .5), 1); artR(g, -22, 3.2, 8, 5.2, 2.2, p.dark, colA(p.steel, .5), 1);
      artL(g, [[-21, -5.8], [-17, -5.8]], p.team, 2); artL(g, [[-21, 5.8], [-17, 5.8]], p.team, 2);
      artP(g, [[-16, -11], [14, -11.6], [21, -8.4], [24, -4.6], [24, 4.6], [21, 8.4], [14, 11.6], [-16, 11]], p.base, colA(p.deep, .94), 1.9);
      artP(g, [[-12, -8], [12, -8.4], [18, -5.4], [19, -2.6], [-11, -2.8]], p.hi, null);
      artP(g, [[-12, 8], [12, 8.4], [18, 5.4], [19, 2.6], [-11, 2.8]], p.lo, null);
      artP(g, [[15, -8.2], [23, -6.2], [25, 0], [23, 6.2], [15, 8.2]], p.steelMid, colA(p.deep, .82), 1.2);
      artC(g, 19.4, 0, 2.4, p.steel, colA(p.deep, .7), .9);
      artC(g, -11, -7.4, 3.4, p.steelMid, colA(p.deep, .82), 1); artC(g, -11, -7.4, 1.4, p.deep, null);
      artR(g, -15, 6.2, 6, 3.2, 1.4, p.team, null);
      artL(g, [[-8, -9.8], [8, -10.2]], p.white, 1.1);
    },
    gun: function(g, tk){
      var p = artPal(tk, this);
      artC(g, 0, 0, 10.2, p.base, colA(p.deep, .94), 1.9);
      artC(g, 0, 0, 6.4, p.hi, null);
      artC(g, -1.4, -1.8, 2.1, p.white, null);
      artR(g, 4, -7.4, 12, 14.8, 3.4, p.steelMid, colA(p.deep, .86), 1.3);
      artR(g, 8, -9.8, 9, 3.2, 1.5, p.steel, colA(p.deep, .75), .9);
      artR(g, 8, 6.6, 9, 3.2, 1.5, p.steel, colA(p.deep, .75), .9);
      artR(g, 11, -4.8, 17, 9.6, 2.8, p.dark, colA(p.steel, .45), 1.2);
      artR(g, 13, -3.6, 12, 7.2, 2.4, p.steel, null);
      artR(g, 27, -7.4, 7, 14.8, 2.6, p.base, colA(p.deep, .88), 1.3);
      artL(g, [[30, -4.4], [30, 4.4]], p.deep, 1.6);
      artL(g, [[32.4, -3.6], [32.4, 3.6]], p.deep, 1.4);
      artL(g, [[-9, 0], [-3, 0]], colA(p.team, .9), 1.6);
    }
  },
  '蜂群': {
    color: '#ffb347', ring: 21,
    hull: function(g, tk){
      var p = artPal(tk, this);
      artGlow(g, p.base, 24);
      artR(g, -11, -17.6, 9, 4.2, 2, p.steelMid, colA(p.deep, .85), 1);
      artR(g, 0, -16.6, 8, 3.6, 1.8, p.steelMid, colA(p.deep, .85), 1);
      artR(g, -11, 13.4, 9, 4.2, 2, p.steelMid, colA(p.deep, .85), 1);
      artR(g, 0, 13, 8, 3.6, 1.8, p.steelMid, colA(p.deep, .85), 1);
      artP(g, [[-15, 0], [-10, -10.4], [2, -12], [13, -6.4], [16, 0], [13, 6.4], [2, 12], [-10, 10.4]], p.base, colA(p.deep, .92), 1.7);
      artP(g, [[-11, 0], [-7, -7], [2, -8.4], [10, -4.4], [12, 0], [10, 4.4], [2, 8.4], [-7, 7]], p.hi, null);
      artP(g, [[-6, -4.6], [2, -5.6], [7, -2.8], [7, 2.8], [2, 5.6], [-6, 4.6]], p.lo, null);
      for (var i = 0; i < 6; i++) { var hx = -3 + (i % 3) * 4.4, hy = -2.2 + Math.floor(i / 3) * 4.4; artP(g, [[hx - 2, hy], [hx - 1, hy - 1.8], [hx + 1, hy - 1.8], [hx + 2, hy], [hx + 1, hy + 1.8], [hx - 1, hy + 1.8]], i < 3 ? p.team : p.steel, colA(p.deep, .7), .7); }
      artP(g, [[-13, 0], [-9, -2.6], [-9, 2.6]], p.team, null);
      artL(g, [[8, -4.8], [13, -2.2]], p.white, .9);
      artL(g, [[8, 4.8], [13, 2.2]], p.white, .9);
    },
    gun: function(g, tk){
      var p = artPal(tk, this);
      var bar = [[4, -6.6, 17, 3], [4, 2.2, 17, 3], [8, -9.8, 13, 2.4], [8, 7.4, 13, 2.4]];
      for (var i = 0; i < bar.length; i++) {
        var b = bar[i];
        artR(g, b[0], b[1], b[2], b[3], 1.4, p.dark, colA(p.steel, .45), .8);
        artR(g, b[0] + 6, b[1] + .5, b[2] - 8, b[3] - 1, .8, p.steel, null);
        artR(g, b[0] + b[2] - 1, b[1] - .3, 3.6, b[3] + .6, 1.2, p.base, colA(p.deep, .85), .8);
      }
      artC(g, 0, 0, 8.2, p.base, colA(p.deep, .92), 1.7);
      artC(g, 0, 0, 5.2, p.hi, null);
      for (var k = 0; k < 6; k++) { var a = k * TAU / 6 + 0.2; artC(g, Math.cos(a) * 4, Math.sin(a) * 4, 1.1, p.team, null); }
      artC(g, 0, 0, 1.5, p.deep, null);
      artL(g, [[-7.6, 0], [-2.4, 0]], p.team, 1.3);
    }
  },
  '堡垒': {
    color: '#c9a37a', ring: 25,
    hull: function(g, tk){
      var p = artPal(tk, this);
      artGlow(g, p.base, 28);
      artR(g, -17, -14.6, 34, 29.2, 7, p.base, colA(p.deep, .94), 2);
      artP(g, [[-17, -14.6], [-7, -14.6], [-7, -7.8], [-13.6, -7.8], [-17, -10.6]], p.steelMid, colA(p.deep, .85), 1.1);
      artP(g, [[-17, 14.6], [-7, 14.6], [-7, 7.8], [-13.6, 7.8], [-17, 10.6]], p.steelMid, colA(p.deep, .85), 1.1);
      artP(g, [[17, -14.6], [7, -14.6], [7, -7.8], [13.6, -7.8], [17, -10.6]], p.steelMid, colA(p.deep, .85), 1.1);
      artP(g, [[17, 14.6], [7, 14.6], [7, 7.8], [13.6, 7.8], [17, 10.6]], p.steelMid, colA(p.deep, .85), 1.1);
      artR(g, -11, -7.6, 22, 15.2, 3, p.lo, colA(p.hi, .45), 1.2);
      artP(g, [[15, -9.4], [23, -11.4], [24, -7.8], [16, -6]], p.steel, colA(p.deep, .85), 1.2);
      artP(g, [[15, 9.4], [23, 11.4], [24, 7.8], [16, 6]], p.steel, colA(p.deep, .85), 1.2);
      artC(g, 22.8, -9.4, 1.6, p.team, null); artC(g, 22.8, 9.4, 1.6, p.team, null);
      artR(g, -16, -2.8, 5, 5.6, 1.8, p.team, null);
      for (var i = -12; i <= 12; i += 6) for (var s = -1; s <= 1; s += 2) artC(g, i, s * 11.8, 1.1, p.steel, colA(p.deep, .65), .7);
      artL(g, [[-10, -5.6], [9, -5.6]], p.white, 1);
      artL(g, [[-10, 5.6], [9, 5.6]], p.white, 1);
    },
    gun: function(g, tk){
      var p = artPal(tk, this);
      artC(g, 0, 0, 9.4, p.base, colA(p.deep, .94), 1.8);
      artC(g, 0, 0, 6, p.hi, null);
      artC(g, 0, 0, 2.6, p.steel, null);
      artR(g, 6, -3.2, 17, 6.4, 2.6, p.dark, colA(p.steel, .5), 1);
      artR(g, 8, -2.3, 11, 4.6, 2, p.steel, null);
      artR(g, 22, -3.2, 4.4, 6.4, 1.6, p.base, colA(p.deep, .85), 1);
      for (var s = -1; s <= 1; s += 2) {
        artR(g, 1, s * 6.6 - 1.5, 14, 3, 1.4, p.steelMid, colA(p.deep, .8), .9);
        artC(g, 16.4, s * 6.6, 2.6, p.team, colA(p.deep, .8), 1);
        artC(g, 16.4, s * 6.6, 1.1, p.white, null);
        artL(g, [[10, s * 11], [18, s * 13.6]], colA(p.team, .8), 1.8);
      }
      artL(g, [[-8, 0], [-3, 0]], colA(p.team, .9), 1.5);
    }
  },
  '指挥': {
    color: '#4dd0e1', ring: 22,
    hull: function(g, tk){
      var p = artPal(tk, this);
      artGlow(g, p.base, 25);
      artR(g, -12, -14.4, 14, 4.2, 2, p.steelMid, colA(p.deep, .85), 1);
      artR(g, -12, 10.2, 14, 4.2, 2, p.steelMid, colA(p.deep, .85), 1);
      artL(g, [[-10, -12.4], [-2, -12.4]], p.team, 1.4); artL(g, [[-10, 12.4], [-2, 12.4]], p.team, 1.4);
      artP(g, [[-16, -9], [8, -11], [19, -6], [20, 0], [19, 6], [8, 11], [-16, 9], [-20, 0]], p.base, colA(p.deep, .92), 1.8);
      artP(g, [[-12, -6.6], [6, -8.2], [14, -4.4], [15, 0], [14, 4.4], [6, 8.2], [-12, 6.6]], p.hi, null);
      artP(g, [[-8, 0], [-2, -3.2], [6, -3.6], [12, 0], [6, 3.6], [-2, 3.2]], p.lo, null);
      artL(g, [[-14, 0], [-22, -10]], p.steelMid, 1.6); artC(g, -22.4, -10.4, 1.8, p.team, colA(p.deep, .6), .8);
      artL(g, [[-14, 2], [-23, 8.6]], p.steelMid, 1.3); artC(g, -23.4, 9, 1.4, p.hi, null);
      artP(g, [[-17, -2.4], [-21.4, -2.4], [-20, -9.6], [-17, -7.2]], p.team, colA(p.deep, .8), 1);
      artC(g, -8, -5.4, 2.2, p.steelMid, colA(p.deep, .8), .8);
      artL(g, [[3, -6], [8, -4]], p.white, 1); artL(g, [[3, 6], [8, 4]], p.white, 1);
      artL(g, [[6, -2.6], [11, 0], [6, 2.6]], colA(p.team, .9), 1.5);
    },
    gun: function(g, tk){
      var p = artPal(tk, this);
      artR(g, 5, -2.8, 21, 5.6, 2.4, p.dark, colA(p.steel, .5), 1);
      artR(g, 8, -2, 13, 4, 1.8, p.steel, null);
      artR(g, 24, -3.4, 5, 6.8, 1.8, p.base, colA(p.deep, .85), 1);
      artC(g, 0, 0, 8.8, p.base, colA(p.deep, .92), 1.7);
      artC(g, 0, 0, 5.6, p.hi, null);
      artC(g, -2.2, -2.4, 1.8, p.white, null);
      artL(g, [[-2, 5.6], [-7, 12]], p.steelMid, 1.4);
      artC(g, -7.2, 12.4, 1.6, p.team, null);
      artC(g, 1.6, -6.4, 2.4, p.steelMid, colA(p.deep, .8), .9);
      artC(g, 1.6, -6.4, 1, p.team, null);
      artL(g, [[-8, 0], [-3, 0]], colA(p.team, .9), 1.5);
    }
  }
};
var ARMOR_COLORS = {};
(function(){ for (var k in ARMOR_ART) ARMOR_COLORS[k] = ARMOR_ART[k].color; })();
function armorColor(kit, variant){
  var base = ARMOR_COLORS[kit] || '#9fb3c8';
  var v = Math.max(0, variant | 0);
  return v ? hueShift(base, (v * 37) % 360) : base;
}
/* 车型预览：图鉴、车库、排位选车共用；与局内 drawTankBody 用同一套 ARMOR_ART 矢量画法。 */
function drawArmorPreview(canvas, kit, opts){
  if (!canvas || !canvas.getContext) return;
  opts = opts || {};
  var g = canvas.getContext('2d');
  if (!g) return;
  var W = canvas.width, H = canvas.height;
  var skin = ARMOR_ART[kit];
  var base = skin ? skin.color : '#7f93a8';
  g.save();
  g.setTransform(1, 0, 0, 1, 0, 0);
  g.clearRect(0, 0, W, H);
  var bg = g.createLinearGradient(0, 0, W, H);
  bg.addColorStop(0, '#0c1928'); bg.addColorStop(0.55, '#0a1320'); bg.addColorStop(1, '#070d15');
  g.fillStyle = bg; g.fillRect(0, 0, W, H);
  var gl = g.createRadialGradient(W * 0.47, H * 0.56, 4, W * 0.47, H * 0.56, W * 0.46);
  gl.addColorStop(0, colA(base, skin ? 0.34 : 0.12)); gl.addColorStop(1, colA(base, 0));
  g.fillStyle = gl; g.fillRect(0, 0, W, H);
  // 战术网格 + 角标
  g.strokeStyle = 'rgba(120,160,200,.13)'; g.lineWidth = Math.max(1, W / 480);
  var step = Math.max(18, W / 14);
  for (var gx = step; gx < W; gx += step) { g.beginPath(); g.moveTo(gx, 0); g.lineTo(gx, H); g.stroke(); }
  for (var gy = step; gy < H; gy += step) { g.beginPath(); g.moveTo(0, gy); g.lineTo(W, gy); g.stroke(); }
  g.strokeStyle = colA(base, 0.6); g.lineWidth = Math.max(1.4, W / 200); g.lineCap = 'round';
  var ct = Math.max(8, W * 0.035);
  [[0, 0, 1, 1], [W, 0, -1, 1], [0, H, 1, -1], [W, H, -1, -1]].forEach(function(c){
    g.beginPath(); g.moveTo(c[0] + c[2] * ct, c[1]); g.lineTo(c[0], c[1]); g.lineTo(c[0], c[1] + c[3] * ct); g.stroke();
  });
  if (!skin) {
    g.strokeStyle = 'rgba(160,190,220,.5)'; g.lineWidth = Math.max(1.5, W / 180); g.setLineDash([Math.max(5, W / 50), Math.max(4, W / 70)]);
    var bw = W * 0.44, bh = H * 0.34, bx = W * 0.5 - bw / 2, by = H * 0.44 - bh / 2;
    roundRect(g, bx, by, bw, bh, bh * 0.25); g.stroke(); g.setLineDash([]);
    g.fillStyle = '#b7cee6'; g.textAlign = 'center'; g.textBaseline = 'middle';
    g.font = '700 ' + Math.round(H * 0.16) + 'px "Microsoft YaHei","PingFang SC",sans-serif';
    g.fillText('AI 自动选型', W / 2, H * 0.44);
    g.fillStyle = 'rgba(160,190,220,.72)';
    g.font = Math.round(H * 0.095) + 'px "Microsoft YaHei","PingFang SC",sans-serif';
    g.fillText('开战后按驾驶风格与队伍补位', W / 2, H * 0.68);
    g.restore(); return;
  }
  // 地面投影
  g.save();
  g.translate(W * 0.47, H * 0.68);
  g.scale(1, 0.3);
  g.beginPath(); g.arc(0, 0, W * 0.26, 0, TAU);
  g.fillStyle = 'rgba(0,0,0,.46)'; g.fill();
  g.restore();
  var s = Math.min(W / 64, H / 46) * (opts.scale || 1);
  g.save();
  g.translate(W * 0.46, H * 0.52);
  g.scale(s, s);
  g.rotate(-0.05);
  var tk = { color: base, team: opts.team == null ? -1 : opts.team };
  skin.hull(g, tk);
  g.save();
  g.rotate(-16 * Math.PI / 180);
  skin.gun(g, tk);
  g.restore();
  g.restore();
  g.restore();
}
/* ---------- 训练木桩：木靶 + 木架 / 血条 / 残骸 / 重生倒计时 ---------- */
function drawDummyTank(g, tk, time){
  var idx = num(tk.idx, 0);
  g.save();
  g.translate(tk.x, tk.y);
  g.fillStyle = 'rgba(3,6,10,.52)';
  g.beginPath(); g.ellipse(2, 7, 25, 12, 0, 0, TAU); g.fill();
  for (var k = 0; k < 4; k++) {
    var a = Math.PI / 4 + k * Math.PI / 2, c = Math.cos(a), s = Math.sin(a);
    artL(g, [[c * 7, s * 7], [c * 25, s * 25]], '#3d2511', 5.6);
    artL(g, [[c * 8, s * 8], [c * 24, s * 24]], '#b3783c', 2.4);
    artC(g, c * 25, s * 25, 2.5, '#d9a15c', '#3b2412', 1);
  }
  g.rotate(Math.sin(time * 1.7 + idx * 1.3) * 0.028);
  artC(g, 0, 0, 21, '#3a2210', '#1c0f06', 2);
  artC(g, 0, 0, 19, '#8a5527', '#5a3416', 1.6);
  artC(g, 0, 0, 16.4, '#d9b061', '#795023', 1.2);
  g.strokeStyle = 'rgba(90,58,22,.52)'; g.lineWidth = 1.1;
  for (var i = 0; i < 18; i++) {
    var sa = i * TAU / 18 + 0.15;
    g.beginPath(); g.moveTo(Math.cos(sa) * 14.6, Math.sin(sa) * 14.6); g.lineTo(Math.cos(sa) * 17.3, Math.sin(sa) * 17.3); g.stroke();
  }
  artC(g, 0, 0, 13.2, '#e2583e', '#7c2c1c', 1.2);
  artC(g, 0, 0, 10.5, '#f4e6c8', null);
  artC(g, 0, 0, 8.1, '#e2583e', null);
  artC(g, 0, 0, 5.5, '#f4e6c8', null);
  artC(g, 0, 0, 3.1, '#e2583e', '#7c2c1c', .9);
  g.strokeStyle = 'rgba(60,32,14,.62)'; g.lineWidth = 1.2;
  g.beginPath();
  g.moveTo(-19, 0); g.lineTo(-13.7, 0); g.moveTo(19, 0); g.lineTo(13.7, 0);
  g.moveTo(0, -19); g.lineTo(0, -13.7); g.moveTo(0, 19); g.lineTo(0, 13.7);
  g.stroke();
  for (var b = 0; b < 4; b++) {
    var ba = Math.PI / 4 + b * Math.PI / 2;
    artC(g, Math.cos(ba) * 17.2, Math.sin(ba) * 17.2, 1.3, '#e8c170', '#5a3416', .7);
  }
  g.fillStyle = 'rgba(255,255,255,.28)';
  g.beginPath(); g.arc(-6, -7, 4.6, 0, TAU); g.fill();
  g.restore();
}
function drawDummyOverlay(g, tk, time){
  var x = tk.x, y = tk.y;
  var maxHp = Math.max(1, num(tk.max_hp, 3000)), hp = Math.max(0, num(tk.hp, 0));
  var bw = 60, bh = 6, bx = x - bw / 2, by = y - 36;
  g.save();
  var label = tk.name || ('木桩 ' + (num(tk.slot, 0) + 1));
  g.font = '800 9px "Microsoft YaHei","PingFang SC",sans-serif';
  g.textAlign = 'center'; g.textBaseline = 'middle';
  var tw = Math.max(36, g.measureText(label).width + 12);
  g.fillStyle = 'rgba(40,26,12,.88)';
  roundRect(g, x - tw / 2, by - 17, tw, 12, 4); g.fill();
  g.strokeStyle = 'rgba(232,193,112,.55)'; g.lineWidth = 1;
  roundRect(g, x - tw / 2, by - 17, tw, 12, 4); g.stroke();
  g.fillStyle = '#ffe3a8'; g.fillText(label, x, by - 10.5);
  g.fillStyle = 'rgba(3,6,10,.86)';
  roundRect(g, bx - 1.5, by - 1.5, bw + 3, bh + 3, 3.5); g.fill();
  g.strokeStyle = 'rgba(232,193,112,.35)'; g.lineWidth = 1;
  roundRect(g, bx - 1.5, by - 1.5, bw + 3, bh + 3, 3.5); g.stroke();
  var frac = clamp(hp / maxHp, 0, 1);
  if (frac > 0) {
    var hg = g.createLinearGradient(bx, 0, bx + bw, 0);
    hg.addColorStop(0, '#ffd166'); hg.addColorStop(1, '#ff9f43');
    g.fillStyle = hg;
    roundRect(g, bx, by, Math.max(1.2, bw * frac), bh, 2.5); g.fill();
    g.fillStyle = 'rgba(255,255,255,.28)';
    roundRect(g, bx + .8, by + .8, Math.max(.5, bw * frac - 1.6), 1.5, .75); g.fill();
  }
  g.restore();
}
function drawDummyWreck(g, tk, time){
  g.save();
  g.translate(tk.x, tk.y);
  g.fillStyle = 'rgba(3,6,10,.45)';
  g.beginPath(); g.ellipse(2, 6, 23, 11, 0, 0, TAU); g.fill();
  g.save(); g.rotate(-0.35); artR(g, -20, -8, 25, 8, 3, '#6b4423', '#2a180b', 1.2); g.restore();
  g.save(); g.rotate(0.42); artR(g, -6, 2, 26, 7, 3, '#80522b', '#2a180b', 1.2); g.restore();
  g.save(); g.rotate(0.9); artR(g, -16, -13, 18, 5, 2.4, '#55351b', '#2a180b', 1); g.restore();
  g.save(); g.rotate(-0.7); g.strokeStyle = '#e2583e'; g.lineWidth = 3; g.beginPath(); g.arc(-2, -2, 11, 0.2, 2.2); g.stroke(); g.restore();
  for (var i = 0; i < 6; i++) { var a = i * 1.13; artC(g, Math.cos(a) * (13 + (i % 3) * 3), Math.sin(a) * (10 + (i % 2) * 4), 1.6, '#d9b061', null); }
  for (var k = 0; k < 3; k++) { var sa = -0.7 + Math.sin(time * 1.8 + k * 1.1) * 0.25; g.strokeStyle = 'rgba(180,190,200,' + (0.22 - k * 0.05) + ')'; g.lineWidth = 2.4; g.beginPath(); g.moveTo(-4 + k * 5, -8 - k * 4); g.quadraticCurveTo(-9 + k * 5 + Math.sin(sa) * 8, -22 - k * 5, -2 + k * 5, -32 - k * 6); g.stroke(); }
  g.restore();
}
function drawDummyRespawn(g, tk, view, time){
  var dd = null, tr = view && view.train;
  if (tr && Array.isArray(tr.dummies)) { for (var i = 0; i < tr.dummies.length; i++) if (tr.dummies[i].idx === tk.idx) { dd = tr.dummies[i]; break; } }
  var rem = dd ? num(dd.respawn_in, 0) : 0;
  var span = tr ? Math.max(.2, num(tr.respawn, 1.2)) : 1.2;
  var frac = rem > 0 ? clamp(1 - rem / span, 0, 1) : 1;
  g.save();
  g.translate(tk.x, tk.y);
  g.strokeStyle = 'rgba(232,193,112,.3)'; g.lineWidth = 2;
  g.beginPath(); g.arc(0, 0, 23, 0, TAU); g.stroke();
  g.strokeStyle = '#ffe3a8'; g.lineWidth = 3; g.lineCap = 'round';
  g.beginPath(); g.arc(0, 0, 23, -Math.PI / 2, -Math.PI / 2 + TAU * frac); g.stroke();
  g.fillStyle = '#ffe3a8'; g.font = '900 10px "Microsoft YaHei","PingFang SC",sans-serif';
  g.textAlign = 'center'; g.textBaseline = 'middle';
  g.strokeStyle = 'rgba(3,7,12,.9)'; g.lineWidth = 3.5; g.lineJoin = 'round';
  var txt = rem > 0 ? ('重生 ' + rem.toFixed(1) + 's') : '重生…';
  g.strokeText(txt, 0, -33); g.fillText(txt, 0, -33);
  g.restore();
}
function drawWreck(g, tk, time){
  if (Forge.active) return;
  if (tk.is_dummy || tk.dummy) { drawDummyWreck(g, tk, time); return; }
  var x = tk.x, y = tk.y;
  var color = tk.color || '#ffb84d';
  g.save();
  g.translate(x, y);
  g.fillStyle = 'rgba(4,7,11,.55)';
  g.beginPath(); g.arc(0, 2, 18, 0, TAU); g.fill();
  g.fillStyle = '#080d13';
  roundRect(g, -15.5, -13, 30, 6.5, 3); g.fill();
  roundRect(g, -15.5, 6.5, 30, 6.5, 3); g.fill();
  g.fillStyle = '#161d27';
  roundRect(g, -13, -10, 26, 20, 5.5); g.fill();
  g.fillStyle = hexA(color, 0.26);
  roundRect(g, -11.5, -8.5, 23, 17, 4.5); g.fill();
  g.strokeStyle = 'rgba(0,0,0,.55)';
  g.lineWidth = 1.5;
  roundRect(g, -13, -10, 26, 20, 5.5); g.stroke();
  g.strokeStyle = 'rgba(110,128,150,.85)';
  g.lineWidth = 3;
  g.lineCap = 'round';
  g.beginPath(); g.moveTo(-9, -8); g.lineTo(9, 8); g.stroke();
  g.beginPath(); g.moveTo(9, -8); g.lineTo(-9, 8); g.stroke();
  g.fillStyle = '#1d2733';
  g.beginPath(); g.arc(3, 2, 6.2, 0, TAU); g.fill();
  g.strokeStyle = '#2c3949';
  g.lineWidth = 2.4;
  g.beginPath(); g.moveTo(4, 1); g.lineTo(13, -5); g.stroke();
  g.fillStyle = hexA(color, 0.35);
  g.beginPath(); g.arc(3, 2, 2.4, 0, TAU); g.fill();
  for (var k = 0; k < 2; k++) {
    var fl = 0.5 + 0.5 * Math.sin(time * 4 + k * 2.1 + (tk.idx || 0));
    g.globalAlpha = 0.35 + fl * 0.35;
    g.fillStyle = k ? '#ff9d4d' : '#ffd27a';
    g.beginPath(); g.arc(-5 + k * 9, 4 - k * 5, 1.5 + fl, 0, TAU); g.fill();
  }
  for (var s = 0; s < 3; s++) {
    var ph = ((time * 0.45 + s * 0.37 + (tk.idx || 0) * 0.31) % 1 + 1) % 1;
    g.globalAlpha = (1 - ph) * 0.26;
    g.fillStyle = '#a7b6c8';
    g.beginPath();
    g.arc(-4 + s * 4 + Math.sin(time * 1.2 + s * 1.7) * 3, -10 - ph * 22, 2.5 + ph * 6, 0, TAU);
    g.fill();
  }
  g.restore();
}

return {
  ARMOR_ART: ARMOR_ART,
  ARMOR_COLORS: ARMOR_COLORS,
  armorColor: armorColor,
  drawArmorPreview: drawArmorPreview,
  drawDummyTank: drawDummyTank,
  drawDummyOverlay: drawDummyOverlay,
  drawDummyRespawn: drawDummyRespawn,
  drawDummyWreck: drawDummyWreck,
  drawWreck: drawWreck,
  colA: colA,
  hueShift: hueShift
};
})();
