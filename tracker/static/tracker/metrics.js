/* Metrics map: draws SVG lines between nodes, highlights relations, shows explanations. */
(function () {
  'use strict';
  var map = document.getElementById('mmap');
  var svg = document.getElementById('mlines');
  if (!map || !svg) return;
  document.documentElement.classList.add('js');
  var edges = JSON.parse(document.getElementById('metrics-edges').textContent);
  var NS = 'http://www.w3.org/2000/svg';
  var selected = null, drawn = [];

  function nodeEl(id) { return map.querySelector('[data-node="' + id + '"]'); }
  function wide() { return window.matchMedia('(min-width: 992px)').matches; }

  function rect(el) {
    var r = el.getBoundingClientRect(), m = map.getBoundingClientRect();
    return {l: r.left - m.left, r: r.right - m.left, t: r.top - m.top, b: r.bottom - m.top,
            cy: (r.top + r.bottom) / 2 - m.top, cx: (r.left + r.right) / 2 - m.left};
  }

  function draw() {
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    drawn = [];
    if (!wide()) return;
    var m = map.getBoundingClientRect();
    svg.setAttribute('width', m.width);
    svg.setAttribute('height', m.height);
    svg.setAttribute('viewBox', '0 0 ' + m.width + ' ' + m.height);
    var labels = document.createElementNS(NS, 'g');
    edges.forEach(function (e) {
      var a = nodeEl(e.src), b = nodeEl(e.dst);
      if (!a || !b) return;
      var ra = rect(a), rb = rect(b), d, mx, my;
      if (Math.abs(ra.cx - rb.cx) < 20) {          // same column: bulge out to the right
        var x = ra.r, bulge = 34;
        d = 'M' + x + ',' + ra.cy + ' C' + (x + bulge) + ',' + ra.cy + ' ' + (x + bulge) + ',' + rb.cy + ' ' + x + ',' + rb.cy;
        mx = x + bulge * 0.75; my = (ra.cy + rb.cy) / 2;
      } else {
        var x1 = ra.r, x2 = rb.l, dx = (x2 - x1) * 0.5;
        d = 'M' + x1 + ',' + ra.cy + ' C' + (x1 + dx) + ',' + ra.cy + ' ' + (x2 - dx) + ',' + rb.cy + ' ' + x2 + ',' + rb.cy;
        mx = (x1 + x2) / 2; my = (ra.cy + rb.cy) / 2;
      }
      var p = document.createElementNS(NS, 'path');
      p.setAttribute('d', d);
      p.setAttribute('class', 'edge ' + e.kind);
      svg.appendChild(p);
      var g = document.createElementNS(NS, 'g');
      g.setAttribute('class', 'elabel ' + e.kind);
      var t = document.createElementNS(NS, 'text');
      t.setAttribute('x', mx); t.setAttribute('y', my); t.setAttribute('text-anchor', 'middle');
      t.setAttribute('dominant-baseline', 'middle');
      t.textContent = e.label;
      g.appendChild(t);
      labels.appendChild(g);
      drawn.push({e: e, path: p, label: g, text: t});
    });
    svg.appendChild(labels);
    drawn.forEach(function (o) {                    // label background needs the text size
      var bb = o.text.getBBox(), r = document.createElementNS(NS, 'rect');
      r.setAttribute('x', bb.x - 4); r.setAttribute('y', bb.y - 2);
      r.setAttribute('width', bb.width + 8); r.setAttribute('height', bb.height + 4); r.setAttribute('rx', 6);
      o.label.insertBefore(r, o.text);
    });
    highlight(selected);
  }

  function highlight(id) {
    var any = !!id;
    drawn.forEach(function (o) {
      var on = any && (o.e.src === id || o.e.dst === id);
      o.path.classList.toggle('active', on);
      o.path.classList.toggle('dim', any && !on);
      o.label.classList.toggle('show', on);
    });
    map.querySelectorAll('.mnode').forEach(function (n) {
      var nid = n.getAttribute('data-node');
      var rel = any && (nid === id || edges.some(function (e) {
        return (e.src === id && e.dst === nid) || (e.dst === id && e.src === nid);
      }));
      n.classList.toggle('rel', rel);
      n.classList.toggle('dimmed', any && !rel);
    });
  }

  function select(id) {
    selected = id;
    map.querySelectorAll('.mnode').forEach(function (n) {
      n.classList.toggle('sel', n.getAttribute('data-node') === id);
    });
    var box = document.getElementById('mexplain');
    box.classList.add('has-sel');
    box.querySelectorAll('.mex').forEach(function (x) {
      x.classList.toggle('on', x.getAttribute('data-for') === id);
    });
    highlight(id);
  }

  map.querySelectorAll('.mnode').forEach(function (n) {
    var id = n.getAttribute('data-node');
    n.addEventListener('click', function () { select(id); });
    n.addEventListener('mouseenter', function () { highlight(id); });
    n.addEventListener('focus', function () { highlight(id); });
    n.addEventListener('mouseleave', function () { highlight(selected); });
    n.addEventListener('blur', function () { highlight(selected); });
  });

  var timer;
  window.addEventListener('resize', function () {
    clearTimeout(timer);
    timer = setTimeout(draw, 80);
  });
  window.addEventListener('load', draw);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(draw);
  draw();
})();
