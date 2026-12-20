// Polling for pages that follow a game on the server (live match, classroom board and student page).
// Every poll is a paid function call, so a forgotten tab must not keep going at full speed:
//  - a hidden tab asks every 15 s, and at once when it's looked at again
//  - after errors it waits longer each time, up to 30 s
//  - it stops for good when the game is gone (403/404) or onState says so
//
// wfPoll({ url, every, onState, onError }) returns { now() } to ask right away.
// onState(state) may return the milliseconds to the next poll, or false to stop. onError(failures, gone) is called
// after each failed poll.
(function () {
    const HIDDEN_MS = 15000, MAX_WAIT_MS = 30000;

    window.wfPoll = function ({ url, every, onState, onError }) {
        let timer = null, busy = false, again = false, stopped = false, failures = 0;

        async function ask() {
            if (stopped) return;
            if (busy) { again = true; return; }
            clearTimeout(timer);
            busy = true;
            let wait = every;
            try {
                const response = await fetch(url, { headers: { Accept: 'application/json' } });
                if (response.status === 403 || response.status === 404) stopped = true;
                if (!response.ok) throw new Error(response.status);
                const next = onState(await response.json());
                failures = 0;
                if (next === false) stopped = true;
                else if (typeof next === 'number') wait = next;
            } catch (e) {
                failures++;
                wait = Math.min(every * 2 ** failures, MAX_WAIT_MS);
                onError(failures, stopped);
            }
            busy = false;
            if (stopped) return;
            if (again) { again = false; ask(); return; }
            timer = setTimeout(ask, document.hidden ? Math.max(wait, HIDDEN_MS) : wait);
        }

        document.addEventListener('visibilitychange', () => { if (!document.hidden) ask(); });
        ask();
        return { now: ask };
    };
})();
