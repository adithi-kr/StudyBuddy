// Focus timer. Everything it needs is kept in localStorage, so a refresh, a
// crash or a lost connection doesn't lose study time.
(function () {
    const $ = id => document.getElementById(id);
    const user = $("focus").dataset.user;
    const TIMER_KEY = "studybuddy-timer-" + user;
    const QUEUE_KEY = "studybuddy-unsaved-" + user;
    const MIN_SECONDS = 60;      // shorter sessions aren't worth saving
    const BREAK_SECONDS = 300;

    const load = (key, fallback) => {
        try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
    };
    const store = (key, value) => {
        try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* private mode: works until refresh */ }
    };

    const newSession = seconds => ({
        id: Date.now().toString(36) + "-" + Math.random().toString(36).slice(2),
        total: seconds,
        left: seconds,
        endsAt: null,            // clock time (ms) when it hits zero, or null when paused
        breakEndsAt: null,
        subject: "",
    });

    let timer = load(TIMER_KEY, null) || newSession(1500);
    let queue = load(QUEUE_KEY, []);
    let sending = false;
    let missed = false;          // ended while the page was closed

    const CIRC = 2 * Math.PI * 52;
    $("ringBar").style.strokeDasharray = CIRC;

    const say = text => { $("session").textContent = text; };
    const cat = text => { if (window.studyCat) window.studyCat.say(text, 4000); };
    const secondsTo = ms => Math.max(0, Math.ceil((ms - Date.now()) / 1000));
    const left = () => timer.endsAt ? Math.min(timer.total, secondsTo(timer.endsAt)) : timer.left;
    const localDate = () => {
        const d = new Date();
        return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
    };

    function draw() {
        const onBreak = !!timer.breakEndsAt;
        const seconds = onBreak ? secondsTo(timer.breakEndsAt) : left();
        const total = onBreak ? BREAK_SECONDS : timer.total;
        $("timer").textContent = Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
        $("ringBar").style.strokeDashoffset = CIRC * (1 - seconds / total);
        $("startBtn").textContent = onBreak ? "▶ End break" : timer.left < timer.total ? "▶ Resume" : "▶ Start";
        $("startBtn").disabled = !!timer.endsAt;
        $("pauseBtn").disabled = !timer.endsAt;
        $("finishBtn").disabled = onBreak || timer.total - left() < MIN_SECONDS;
        $("breakBtn").disabled = onBreak;
        $("missed").hidden = !missed;
        $("controls").hidden = missed;
        $("setBtn").disabled = missed;
    }

    function change(update) {
        Object.assign(timer, update);
        store(TIMER_KEY, timer);
        draw();
    }

    // ---------- Saving ----------
    // A session goes into the queue first and leaves it once the server has it.
    // The server ignores an id it already knows, so trying again is always safe.
    async function sendQueue() {
        if (sending) return;
        sending = true;
        try {
            while (queue.length) {
                const res = await fetch("/save_session", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(queue[0]),
                });
                if (res.status === 401) throw new Error("Log in again and it will be saved.");
                if (!res.ok && res.status !== 400) throw new Error("It will be saved when the connection is back.");
                if (res.status === 400) say("⚠️ " + (await res.json()).error);
                const sent = queue[0].client_id;
                // another tab may have added sessions meanwhile
                queue = load(QUEUE_KEY, queue).filter(s => s.client_id !== sent);
                store(QUEUE_KEY, queue);
            }
        } catch (e) {
            const known = e instanceof Error && e.name === "Error";
            say("⚠️ Your session is safe on this device. " + (known ? e.message : "It will be saved when the connection is back."));
        } finally {
            sending = false;
        }
    }

    function saveSession(seconds, date) {
        queue = load(QUEUE_KEY, queue);
        queue.push({ client_id: timer.id, duration: seconds, subject: $("subject").value, date: date });
        store(QUEUE_KEY, queue);
        const subject = timer.subject;
        timer = newSession(timer.total);
        change({ subject: subject });
        say("📚 " + Math.round(seconds / 60) + " min saved. Great job!");
        sendQueue();
    }

    // ---------- Buttons ----------
    $("setBtn").onclick = () => {
        const seconds = Math.round($("minutes").value * 60);
        if (!(seconds >= MIN_SECONDS && seconds <= 36000)) return say("Choose between 1 and 600 minutes.");
        if (timer.total - left() >= MIN_SECONDS && !confirm("Drop the session you've started?")) return;
        timer = newSession(seconds);
        change({ subject: $("subject").value });
        say("");
    };
    $("startBtn").onclick = () => {
        say("");
        change({ breakEndsAt: null, endsAt: Date.now() + timer.left * 1000 });
    };
    $("pauseBtn").onclick = () => change({ left: left(), endsAt: null });
    $("finishBtn").onclick = () => saveSession(timer.total - left(), localDate());
    $("breakBtn").onclick = () => {
        change({ left: left(), endsAt: null, breakEndsAt: Date.now() + BREAK_SECONDS * 1000 });
        cat("Break time! Stretch 🧘");
    };
    $("subject").oninput = () => change({ subject: $("subject").value });
    $("keepBtn").onclick = () => { missed = false; saveSession(timer.total, timer.endDate); };
    $("dropBtn").onclick = () => {
        missed = false;
        timer = newSession(timer.total);
        change({ subject: $("subject").value });
        say("");
    };

    // ---------- Clock ----------
    // Works out the time from the clock, because browsers slow timers down
    // when the tab is in the background.
    function tick() {
        if (missed) return;
        if (timer.breakEndsAt && Date.now() >= timer.breakEndsAt) {
            change({ breakEndsAt: null });
            say("☕ Break over. Press Resume when you're ready.");
            cat("Break's over! 📚");
        } else if (timer.endsAt && Date.now() >= timer.endsAt) {
            saveSession(timer.total, localDate());
            cat("Session done! Great job 🎉");
        } else {
            draw();
        }
    }

    // ---------- Coming back to the page ----------
    $("subject").value = timer.subject;
    if (timer.endsAt && Date.now() >= timer.endsAt) {
        // We can't know if you kept studying with the page closed, so ask
        missed = true;
        const ended = new Date(timer.endsAt - new Date(timer.endsAt).getTimezoneOffset() * 60000);
        timer.endDate = ended.toISOString().slice(0, 10);
        say("Your " + Math.round(timer.total / 60) + " min session ended while this page was closed. Did you finish it?");
    }
    draw();
    setInterval(tick, 500);
    window.addEventListener("online", sendQueue);
    sendQueue();
})();
