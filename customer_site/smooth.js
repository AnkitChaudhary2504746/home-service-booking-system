/* Makes every click one calm movement.

   Streamlit sends a changed page piece by piece, and removes the old pieces at the end. For a moment,
   the customer would see a mix of both, and everything would jump. So the browser keeps showing the
   old page until the new one is complete, and then glides from one to the other. What glides where
   is in theme.css (view-transition-name). Older browsers show the new page at once. */
(() => {
  if (window.isSmooth) return;
  window.isSmooth = true;

  const LONGEST_WAIT = 1500; // After that, showing an unfinished page is better than a frozen one.
  const NO_ANSWER = 600; // The click did not ask the server for anything.
  const MARGIN = 20;
  const canGlide = Boolean(document.startViewTransition);

  const find = (selector) => document.querySelector(selector);
  const app = () => find('[data-testid="stApp"]');
  const openStep = () => find('[class*="st-key-step-"][class*="-open"]');
  const nameOf = (step) => step?.className.match(/st-key-step-(\w+)/)?.[1] ?? "";

  /** Resolves when the server has sent the whole page. */
  function complete() {
    return new Promise((resolve) => {
      let hasStarted = false;
      let quiet;
      const finish = () => {
        observer.disconnect();
        [quiet, noAnswer, tooLong].forEach(clearTimeout);
        resolve();
      };
      const check = () => {
        clearTimeout(quiet);
        if (app().dataset.testScriptState !== "notRunning") hasStarted = true;
        // Leaving a text field and clicking a button are two requests, one right after the other.
        else if (hasStarted) quiet = setTimeout(finish, 40);
      };
      const observer = new MutationObserver(check);
      const noAnswer = setTimeout(() => hasStarted || finish(), NO_ANSWER);
      const tooLong = setTimeout(finish, LONGEST_WAIT);
      observer.observe(app(), { attributeFilter: ["data-test-script-state"] });
      check();
    });
  }

  /** When another step opened, bring it into view. Moves the page as little as possible. */
  function showStep(before, behavior) {
    const step = openStep();
    const steps = find(".st-key-steps");
    if (!steps || nameOf(step) === before) return;
    const menu = find(".st-key-menu");
    const isMenuBelow = menu && getComputedStyle(menu).position === "fixed";
    const screenEnd = innerHeight - (isMenuBelow ? menu.offsetHeight : 0);
    const toTop = steps.getBoundingClientRect().top - MARGIN;
    const toBottom = (step ?? steps).getBoundingClientRect().bottom + MARGIN - screenEnd;
    // The beginning of the steps is more important than the end.
    const top = Math.min(toTop, Math.max(0, toBottom));
    if (top) find('[data-testid="stMain"]').scrollBy({ top, behavior });
  }

  /** `act` runs when the browser has its picture of the old page. */
  function glide(act = () => {}) {
    const before = nameOf(openStep());
    if (!canGlide) {
      const isCalm = matchMedia("(prefers-reduced-motion: reduce)").matches;
      complete().then(() => showStep(before, isCalm ? "instant" : "smooth"));
      return;
    }
    // The scrolling is a part of the movement, so here it happens at once.
    const movement = document.startViewTransition(async () => {
      act();
      await complete();
      showStep(before, "instant");
      const after = nameOf(openStep());
      document.documentElement.dataset.changed = after === before ? "" : `${before} ${after}`;
    });
    // Another click can end the movement early. That is no problem.
    movement.ready.catch(() => {});
    movement.finished.catch(() => {});
  }

  const CLICKS = '[data-testid="stMain"] button, [data-testid="stMain"] [data-testid="stPageLink"] a';
  const CHANGE_NOTHING = ':disabled, [aria-checked="true"], [data-testid="stDownloadButton"] *';
  let isRepeated = false;

  document.addEventListener(
    "click",
    (event) => {
      const clicked = event.target.closest?.(CLICKS);
      const opensTab = event.metaKey || event.ctrlKey || event.shiftKey || event.altKey;
      if (!clicked || isRepeated || opensTab || clicked.matches(CHANGE_NOTHING)) return;
      if (!canGlide || !clicked.matches("a")) {
        glide();
        return;
      }
      // A link empties the page at once, before there is a picture of it. So the click waits for that.
      event.preventDefault();
      event.stopPropagation();
      glide(() => {
        isRepeated = true;
        clicked.click();
        isRepeated = false;
      });
    },
    true,
  );
  document.addEventListener(
    "keydown",
    ({ key, target }) => {
      if (key === "Enter" && target.matches?.('[data-testid="stForm"] input')) glide();
    },
    true,
  );
})();
