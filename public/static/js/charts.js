// Charts for Quiz history (a line per quiz) and My Progress (a column per category). Both share one look: hairline
// grid at 0/50/100%, a tooltip that follows the pointer or the arrow keys, and an entrance animation that plays once
// when the chart scrolls into view (app.css, "Charts"). With reduced motion the chart simply shows.
//
// Each point or column: {pct, value, title, sub} (value/title/sub are the tooltip's three lines); columns also have
// {label, color} and may have {text}: what to write on top instead of the percentage ('' writes nothing). The box is the element the chart is drawn into; its tooltip is made here.
(function () {
    const NS = 'http://www.w3.org/2000/svg';
    const H = 220;

    function el(name, attrs, parent) {
        const node = document.createElementNS(NS, name);
        for (const k in attrs) node.setAttribute(k, attrs[k]);
        if (parent) parent.appendChild(node);
        return node;
    }

    function tooltip(box) {
        let tip = box.querySelector('.chart-tooltip');
        if (!tip) {
            tip = document.createElement('div');
            tip.className = 'chart-tooltip';
            tip.hidden = true;
            tip.innerHTML = '<strong class="tt-value"></strong><span class="tt-topic"></span><span class="tt-date"></span>';
            box.appendChild(tip);
        }
        return tip;
    }

    function grid(svg, W, pad, y) {
        [0, 50, 100].forEach(v => {
            el('line', { x1: pad.left, x2: W - pad.right, y1: y(v), y2: y(v), class: 'chart-grid' }, svg);
            el('text', { x: pad.left - 8, y: y(v), class: 'chart-tick', 'text-anchor': 'end', 'dominant-baseline': 'middle' }, svg)
                .textContent = v + '%';
        });
    }

    // Draws with `draw(W)` (returns {svg, xOf(i), yOf(i)}), redraws on resize, plays the entrance once, and moves the
    // tooltip with the pointer (nearest item) and the arrow keys.
    function mount(box, items, draw, pad) {
        const tip = tooltip(box);
        let played = false, waiting = true, active = items.length - 1, geo = null;

        function render() {
            box.querySelector('svg')?.remove();
            geo = draw(box.clientWidth);
            geo.svg.classList.add('chart-svg');
            if (waiting) geo.svg.classList.add('chart-wait');
            box.insertBefore(geo.svg, tip);
        }

        function play() {
            if (played) return;
            played = true;
            waiting = false;
            geo.svg.classList.remove('chart-wait');
            geo.svg.classList.add('chart-play');
        }

        function show(i) {
            active = Math.max(0, Math.min(items.length - 1, i));
            const item = items[active];
            const cx = geo.xOf(active), cy = geo.yOf(active);
            const cross = geo.svg.querySelector('.chart-crosshair'), dot = geo.svg.querySelector('.chart-dot-active');
            if (cross) { cross.setAttribute('x1', cx); cross.setAttribute('x2', cx); cross.setAttribute('visibility', 'visible'); }
            if (dot) { dot.setAttribute('cx', cx); dot.setAttribute('cy', cy); dot.setAttribute('visibility', 'visible'); }
            geo.svg.querySelectorAll('.chart-bar').forEach((bar, j) => bar.classList.toggle('is-active', j === active));
            tip.querySelector('.tt-value').textContent = item.value;
            tip.querySelector('.tt-topic').textContent = item.title;
            tip.querySelector('.tt-date').textContent = item.sub || '';
            tip.hidden = false;
            tip.style.left = Math.min(Math.max(cx - tip.offsetWidth / 2, 0), box.clientWidth - tip.offsetWidth) + 'px';
            tip.style.top = Math.max(cy - tip.offsetHeight - 14, 0) + 'px';
        }

        function hide() {
            tip.hidden = true;
            geo.svg.querySelector('.chart-crosshair')?.setAttribute('visibility', 'hidden');
            geo.svg.querySelector('.chart-dot-active')?.setAttribute('visibility', 'hidden');
            geo.svg.querySelectorAll('.chart-bar.is-active').forEach(bar => bar.classList.remove('is-active'));
        }

        box.addEventListener('pointermove', e => {
            const rect = box.getBoundingClientRect();
            const x = e.clientX - rect.left;
            let best = 0;
            items.forEach((_item, i) => { if (Math.abs(geo.xOf(i) - x) < Math.abs(geo.xOf(best) - x)) best = i; });
            show(best);
        });
        box.addEventListener('pointerleave', hide);
        box.addEventListener('focus', () => show(active));
        box.addEventListener('blur', hide);
        box.addEventListener('keydown', e => {
            if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
            e.preventDefault();
            const step = e.key === 'ArrowRight' ? 1 : -1;
            show(active + (document.dir === 'rtl' ? -step : step));
        });

        render();
        new ResizeObserver(() => { render(); hide(); }).observe(box);
        if (window.matchMedia('(prefers-reduced-motion: reduce)').matches || !('IntersectionObserver' in window)) {
            played = true;
            waiting = false;
            geo.svg.classList.remove('chart-wait');
            return;
        }
        const seen = new IntersectionObserver(entries => {
            if (entries.some(e => e.isIntersecting)) { play(); seen.disconnect(); }
        }, { threshold: .35 });
        seen.observe(box);
    }

    // A line through the points, oldest first: the line draws itself left to right and the dots pop in behind it
    function line(box, points, xLabel) {
        const pad = { top: 16, right: 44, bottom: 28, left: 40 };
        mount(box, points, W => {
            const plotW = W - pad.left - pad.right, plotH = H - pad.top - pad.bottom;
            const x = i => pad.left + (points.length === 1 ? plotW / 2 : (i / (points.length - 1)) * plotW);
            const y = pct => pad.top + (1 - pct / 100) * plotH;
            const svg = el('svg', { width: W, height: H, viewBox: `0 0 ${W} ${H}`, 'aria-hidden': 'true' });
            grid(svg, W, pad, y);
            (points.length === 1 ? [0] : [0, points.length - 1]).forEach(i => {
                el('text', { x: x(i), y: H - 8, class: 'chart-tick', 'text-anchor': 'middle' }, svg).textContent = xLabel(i);
            });
            const coords = points.map((p, i) => [x(i), y(p.pct)]);
            if (coords.length > 1) {
                const path = coords.map(c => c.join(',')).join(' L');
                el('path', { d: `M${coords[0][0]},${y(0)} L${path} L${coords[coords.length - 1][0]},${y(0)} Z`, class: 'chart-area' }, svg);
                const stroke = el('path', { d: 'M' + path, class: 'chart-line', pathLength: 1000 }, svg);
                stroke.style.setProperty('--len', 1000);
            }
            if (points.length <= 40) {
                coords.forEach((c, i) => el('circle', { cx: c[0], cy: c[1], r: 4, class: 'chart-dot',
                    style: `--d:${points.length === 1 ? 0 : Math.round(1300 * i / (points.length - 1))}` }, svg));
            }
            const last = coords[coords.length - 1];
            el('circle', { cx: last[0], cy: last[1], r: 5, class: 'chart-dot chart-dot-last', style: '--d:1300' }, svg);
            el('text', { x: last[0] + 10, y: last[1], class: 'chart-end-label', 'dominant-baseline': 'middle', style: '--d:1350' }, svg)
                .textContent = points[points.length - 1].pct + '%';
            el('line', { y1: pad.top, y2: pad.top + plotH, class: 'chart-crosshair', visibility: 'hidden' }, svg);
            el('circle', { r: 6, class: 'chart-dot chart-dot-active', visibility: 'hidden' }, svg);
            return { svg, xOf: i => x(i), yOf: i => y(points[i].pct) };
        }, pad);
    }

    // A column per item in its own colour: the columns grow up from the baseline one after another, then their values
    // fade in on top. The label (an emoji) sits under each column.
    function bars(box, columns) {
        const pad = { top: 26, right: 12, bottom: 34, left: 40 };
        mount(box, columns, W => {
            const plotW = W - pad.left - pad.right, plotH = H - pad.top - pad.bottom;
            const band = plotW / columns.length;
            const barW = Math.min(band * .58, 56);
            const x = i => pad.left + band * (i + .5);
            const y = pct => pad.top + (1 - pct / 100) * plotH;
            const svg = el('svg', { width: W, height: H, viewBox: `0 0 ${W} ${H}`, 'aria-hidden': 'true' });
            grid(svg, W, pad, y);
            columns.forEach((c, i) => {
                const top = Math.min(y(c.pct), y(0) - 3);  // A 0% column still shows a sliver
                el('rect', { x: x(i) - barW / 2, y: top, width: barW, height: y(0) - top, rx: Math.min(8, barW / 4),
                    class: 'chart-bar', style: `--d:${i * 120};fill:${c.color}` }, svg);
                el('text', { x: x(i), y: top - 7, class: 'chart-bar-label', 'text-anchor': 'middle', style: `--d:${i * 120 + 700}` }, svg)
                    .textContent = c.text !== undefined ? c.text : c.pct + '%';
                el('text', { x: x(i), y: H - 10, class: 'chart-cat-label', 'text-anchor': 'middle' }, svg).textContent = c.label;
            });
            return { svg, xOf: i => x(i), yOf: i => Math.min(y(columns[i].pct), y(0) - 3) };
        }, pad);
    }

    window.WFCharts = { line, bars };
})();
