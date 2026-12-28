/* What can be typed into a field: everything else never appears.

   The rules for mobile numbers come from the Settings of the admin page, through theme.py. */
(() => {
  if (window.hasFieldRules) return;
  window.hasFieldRules = true;

  const setting = (name) =>
    getComputedStyle(document.documentElement).getPropertyValue(name).replace(/["\s]/g, "");
  const digitsOf = (text) => text.replace(/\D/g, "");

  function mobile(text) {
    const most = Number(setting("--mobile-digits")) || 15;
    const code = digitsOf(setting("--country-code"));
    const digits = digitsOf(text);
    const hasCode = text.trim().startsWith("+") || digits.length > most;
    return (hasCode && digits.startsWith(code) ? digits.slice(code.length) : digits).slice(0, most);
  }

  const RULES = {
    '[class*="_mobile_number"] input': mobile,
    // Letters of every language, with their marks, and what else is part of a name.
    ".st-key-book_name input, .st-key-profile_name input": (text) =>
      text.replace(/[^\p{L}\p{M} .'’-]/gu, ""),
    '[class*="_email"] input': (text) => text.replace(/\s/g, ""),
    ".st-key-login_code input, .st-key-one_code input": (text) => digitsOf(text).slice(0, 6),
    ".st-key-one_reference input": (text) => text.toUpperCase().replace(/[^A-Z0-9-]/g, ""),
  };
  // React watches the property of each field, so the value is set in the way the browser does it.
  const { set } = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value");

  // On the way down, so before Streamlit sees the new value. Typing, pasting and autofill all come here.
  document.addEventListener(
    "input",
    ({ target, isComposing }) => {
      if (isComposing || !(target instanceof HTMLInputElement)) return;
      const rule = Object.entries(RULES).find(([selector]) => target.matches(selector))?.[1];
      const clean = rule?.(target.value);
      if (clean === undefined || clean === target.value) return;
      const cursor = target.type === "email" ? null : target.selectionStart;
      const removed = target.value.length - clean.length;
      set.call(target, clean);
      if (cursor !== null) target.setSelectionRange(cursor - removed, cursor - removed);
    },
    true,
  );
})();
