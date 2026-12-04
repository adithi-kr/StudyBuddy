// 🐈‍⬛ StudyBuddy black cat: wanders along the bottom of the page,
// follows your cursor, sits when it reaches you, naps when you're idle,
// and says something encouraging when you click it.
(function () {
    const cat = document.getElementById("cat");
    const bubble = document.getElementById("catBubble");
    const toggle = document.getElementById("catToggle");
    if (!cat) return;

    const messages = [
        "Meow! You've got this 💪",
        "One more page? 📖",
        "Purrfect focus! ✨",
        "Don't forget water 💧",
        "Stretch break? 🧘",
        "I believe in you 🖤",
        "Tiny steps count 🐾",
        "Mrrp… study time!",
        "Proud of you 💜",
    ];

    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let WIDTH = cat.offsetWidth || 110;
    const SPEED = 1.8;          // px per frame
    const SLEEP_AFTER = 15000;  // ms idle before napping

    let x = Math.random() * (window.innerWidth - WIDTH);
    let target = x;
    let state = "";
    let lastMouse = 0;
    let lastActivity = Date.now();
    let wanderAt = Date.now() + 3000;
    let bubbleTimer;

    // ---- show / hide toggle (remembered per browser) ----
    function store(key, val) {
        try {
            if (val === undefined) return localStorage.getItem(key);
            localStorage.setItem(key, val);
        } catch (e) { return null; }
    }

    function applyHidden(hidden) {
        document.body.classList.toggle("cat-hidden", hidden);
        if (toggle) toggle.textContent = hidden ? "🐈‍⬛ Show cat" : "🐈‍⬛ Hide cat";
    }

    applyHidden(store("sb-cat-hidden") === "1");
    if (toggle) {
        toggle.addEventListener("click", () => {
            const hidden = !document.body.classList.contains("cat-hidden");
            applyHidden(hidden);
            store("sb-cat-hidden", hidden ? "1" : "0");
        });
    }

    // ---- state helpers ----
    function setState(s) {
        if (s === state) return;
        cat.classList.remove("walking", "sitting", "sleeping");
        cat.classList.add(s);
        state = s;
    }

    function say(text, ms) {
        bubble.textContent = text;
        bubble.classList.add("show");
        clearTimeout(bubbleTimer);
        bubbleTimer = setTimeout(() => bubble.classList.remove("show"), ms || 2600);
    }

    // Lets other pages make the cat talk, e.g. window.studyCat.say("Break time!")
    window.studyCat = { say: say };

    function clampX(v) {
        return Math.max(0, Math.min(window.innerWidth - WIDTH, v));
    }

    // ---- input ----
    window.addEventListener("mousemove", (e) => {
        lastMouse = Date.now();
        lastActivity = Date.now();
        target = clampX(e.clientX - WIDTH / 2);
    });

    ["keydown", "scroll", "touchstart"].forEach((ev) =>
        window.addEventListener(ev, () => { lastActivity = Date.now(); }, { passive: true })
    );

    window.addEventListener("resize", () => {
        WIDTH = cat.offsetWidth || WIDTH;
        x = clampX(x);
        target = clampX(target);
    });

    function pet(e) {
        lastActivity = Date.now();
        const wasSleeping = state === "sleeping";
        setState("sitting");
        target = x;
        say(wasSleeping ? "*yawn* … oh hi! 😺" : messages[Math.floor(Math.random() * messages.length)]);

        const heart = document.createElement("div");
        heart.className = "cat-heart";
        heart.textContent = "💜";
        const rect = cat.getBoundingClientRect();
        heart.style.left = (e && e.clientX ? e.clientX : rect.left + WIDTH / 2) - 10 + "px";
        heart.style.top = rect.top - 10 + "px";
        document.body.appendChild(heart);
        setTimeout(() => heart.remove(), 1200);
    }

    cat.addEventListener("click", pet);
    cat.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pet(); }
    });

    // ---- main loop ----
    function render() {
        cat.style.transform = "translateX(" + x + "px)";
    }

    if (reduceMotion) {
        x = clampX(window.innerWidth - WIDTH - 20);
        setState("sitting");
        render();
        return;
    }

    function tick() {
        const now = Date.now();
        const followingMouse = now - lastMouse < 4000;

        // wander on its own when you're not moving the mouse
        if (!followingMouse && now > wanderAt && state !== "sleeping") {
            target = clampX(Math.random() * window.innerWidth);
            wanderAt = now + 6000 + Math.random() * 8000;
        }

        const dx = target - x;
        if (Math.abs(dx) > 3) {
            x += Math.sign(dx) * Math.min(SPEED, Math.abs(dx));
            cat.classList.toggle("flip", dx < 0);
            setState("walking");
        } else if (now - lastActivity > SLEEP_AFTER) {
            setState("sleeping");
        } else {
            setState("sitting");
        }

        render();
        requestAnimationFrame(tick);
    }

    setState("sitting");
    render();
    requestAnimationFrame(tick);
})();
