/** Fills the placeholders of an email text with examples, for the preview. */
export function fillIn(text: string, values: Record<string, string>): string {
  return text.replace(/\{([^{}]*)\}/g, (whole, name: string) => values[name] ?? whole);
}

export function unknownPlaceholders(text: string, known: string[]): string[] {
  const used = [...text.matchAll(/\{([^{}]*)\}/g)].map((match) => match[1] ?? "");
  return [...new Set(used)].filter((name) => !known.includes(name));
}
