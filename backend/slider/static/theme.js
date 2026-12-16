(() => {
    const storageKey = "slider-theme";
    const modes = ["light", "dark", "auto"];
    const icons = {light: "☀︎", dark: "☾", auto: "◐"};
    const prefersDark = window.matchMedia("(prefers-color-scheme: dark)");
    let mode = "auto";

    try {
        const savedMode = localStorage.getItem(storageKey);
        if (modes.includes(savedMode)) mode = savedMode;
    } catch {
        // The switch still works for this page when storage is unavailable.
    }

    function applyTheme() {
        document.documentElement.dataset.bsTheme = mode === "auto"
            ? (prefersDark.matches ? "dark" : "light")
            : mode;
    }

    applyTheme();
    prefersDark.addEventListener("change", applyTheme);

    document.addEventListener("DOMContentLoaded", () => {
        const toggle = document.getElementById("theme-toggle");
        const icon = toggle.querySelector("span");
        const labels = {
            light: toggle.dataset.labelLight,
            dark: toggle.dataset.labelDark,
            auto: toggle.dataset.labelAuto,
        };

        function updateToggle() {
            icon.textContent = icons[mode];
            toggle.setAttribute("aria-label", labels[mode]);
            toggle.title = labels[mode];
        }

        updateToggle();
        toggle.addEventListener("click", () => {
            mode = modes[(modes.indexOf(mode) + 1) % modes.length];
            applyTheme();
            updateToggle();
            try {
                localStorage.setItem(storageKey, mode);
            } catch {
                // Keep the selected mode in memory for this page.
            }
        });
    });
})();
