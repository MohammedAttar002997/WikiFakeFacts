// The daily case (/case): asks the suspects without reloading, and shares the result. The page works without this too.
(function () {
    const share = document.getElementById('caseShare');
    if (share) share.addEventListener('click', async () => {
        const { text, url, copied } = share.dataset;
        if (navigator.share) {
            try { await navigator.share({ title: 'WikiFakeFact', text, url }); } catch (e) { /* cancelled */ }
            return;
        }
        try {
            await navigator.clipboard.writeText(text + ' ' + url);
            share.querySelector('span').textContent = copied;
        } catch (e) { /* no clipboard: the address bar has the link */ }
    });

    const form = document.getElementById('caseForm'), panel = document.getElementById('caseAsk');
    if (!panel) return;
    const input = document.getElementById('question'), button = document.getElementById('askButton');
    const status = document.getElementById('caseStatus'), words = form.dataset;
    const cards = [...form.querySelectorAll('.case-suspect')], accuse = [...form.querySelectorAll('[data-accuse-button]')];
    let busy = false;

    const picked = () => cards.find(card => { const radio = card.querySelector('input[name="suspect"]'); return radio && radio.checked; });
    const mark = () => cards.forEach(card => card.classList.toggle('is-picked', card === picked()));
    form.addEventListener('change', event => { if (event.target.name === 'suspect') { mark(); input.focus({ preventScroll: true }); } });
    mark();

    panel.querySelectorAll('[data-idea]').forEach(idea => idea.addEventListener('click', () => {
        input.value = idea.textContent; input.focus({ preventScroll: true });
    }));
    accuse.forEach(b => b.addEventListener('click', event => {
        const name = b.closest('.case-suspect').dataset.name;
        if (busy || !confirm(words.accuse.replace('{name}', name))) event.preventDefault();
    }));

    function bubble(card, kind, text) {
        const box = document.createElement('div');
        box.className = 'case-' + kind;
        box.dir = 'auto';
        box.textContent = text;
        card.querySelector('.case-talk').append(box);
        return box;
    }
    function lock(on) {
        busy = on;
        input.readOnly = on;
        [button, ...accuse].forEach(b => { b.disabled = on; });
    }
    function showLeft(left) {
        status.textContent = !left ? words.none : left === 1 ? words.one : words.many.replace('{n}', left);
        if (left) return;
        panel.hidden = true;
        form.querySelectorAll('input[name="suspect"], label[for^="ask"]').forEach(e => e.remove());
        cards.forEach(card => card.classList.remove('is-picked'));
    }

    form.addEventListener('submit', async event => {
        event.preventDefault();
        const card = picked(), question = input.value.trim();
        if (busy || !card || !question) return;
        const body = new FormData(form);
        lock(true);
        const asked = bubble(card, 'q', question), wait = bubble(card, 'a', '…');
        wait.classList.add('is-waiting');
        asked.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
        input.value = '';
        status.textContent = words.thinking.replace('{name}', card.dataset.name);
        let data;
        try {
            data = await (await fetch(form.action, { method: 'POST', body, headers: { 'X-Requested-With': 'fetch', Accept: 'application/json' } })).json();
        } catch (e) {
            data = { error: words.error };
        }
        lock(false);
        if (data.answer) {
            wait.textContent = data.answer;
            wait.classList.remove('is-waiting');
            showLeft(data.left);
        } else {
            asked.remove(); wait.remove();
            input.value = question;
            status.textContent = data.error || words.error;
        }
    });
})();
