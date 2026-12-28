/**
 * What can be typed into a field, and whether it is right.
 *
 * The server checks everything again and has the last word. These checks only say it sooner.
 */
import type { BusinessSettings } from "../api/types";

export type MobileRules = Pick<BusinessSettings, "country_code" | "mobile_digits">;
export type Check = (value: string) => string | undefined;

// What can be typed: everything else never appears in the field.

export const onlyDigits = (text: string) => text.replace(/\D/g, "");
/** Letters of every language, with their marks, and what else is part of a name. */
export const onlyName = (text: string) => text.replace(/[^\p{L}\p{M} .'’-]/gu, "");
export const onlyEmail = (text: string) => text.replace(/\s/g, "");
export const onlyPhone = (text: string) => text.replace(/[^\d+ ().-]/g, "");
export const onlyCountryCode = (text: string) => {
  const digits = onlyDigits(text).slice(0, 4);
  return digits || text.includes("+") ? `+${digits}` : "";
};

/** Digits, and one dot with at most two digits after it. */
export function onlyAmount(text: string): string {
  const [whole = "", ...rest] = text.replace(/[^\d.]/g, "").split(".");
  return rest.length > 0 ? `${whole}.${rest.join("").slice(0, 2)}` : whole;
}

/** The digits after the country code. Also understands a pasted "+91 98765-43210". */
export function mobileDigits(text: string, { country_code, mobile_digits }: MobileRules): string {
  const digits = onlyDigits(text);
  const code = onlyDigits(country_code);
  const hasCode =
    text.trim().startsWith(country_code) ||
    (digits.length > mobile_digits && digits.startsWith(code));
  return hasCode ? digits.slice(code.length) : digits;
}

/** The whole number, such as "+919876543210", the way it is saved. */
export function fullMobile(text: string, rules: MobileRules): string {
  const digits = mobileDigits(text, rules);
  return digits && rules.country_code + digits;
}

// Whether it is right: a message for the person who typed it, or undefined.

const REQUIRED = "This is required.";

export const text =
  (least = 1, most = Infinity): Check =>
  (value) => {
    const length = value.trim().length;
    if (length === 0) return REQUIRED;
    if (length < least) return `Use at least ${least} characters.`;
    return length > most ? `Use at most ${most} characters.` : undefined;
  };

export const personName: Check = (value) => {
  if (!value.trim()) return REQUIRED;
  return (value.match(/\p{L}/gu) ?? []).length < 2 ? "Use at least 2 letters." : undefined;
};

export const email: Check = (value) => {
  if (!value.trim()) return REQUIRED;
  return /^[^\s@]+@[^\s@.]+(\.[^\s@.]+)*\.[^\s@.]{2,}$/.test(value.trim())
    ? undefined
    : "Enter an email address like name@example.com.";
};

export const mobile =
  (rules: MobileRules): Check =>
  (value) => {
    const digits = mobileDigits(value, rules);
    if (!digits) return REQUIRED;
    return digits.length === rules.mobile_digits
      ? undefined
      : `Enter ${rules.mobile_digits} digits. You have ${digits.length}.`;
  };

/** Can also be a landline, so only the length is checked. */
export const phone: Check = (value) => {
  const { length } = onlyDigits(value);
  return length >= 7 && length <= 15 ? undefined : "Enter 7 to 15 digits.";
};

export const countryCode: Check = (value) =>
  /^\+[1-9]\d{0,3}$/.test(value) ? undefined : "Enter a code such as +91.";

export const whole =
  (least: number, most: number): Check =>
  (value) => {
    if (!/^\d+$/.test(value.trim())) return "Enter a whole number.";
    if (Number(value) < least) return `Must be ${least} or more.`;
    return Number(value) > most ? `Must be ${most} or less.` : undefined;
  };

export const price: Check = (value) => {
  if (!/^\d+(\.\d{1,2})?$/.test(value.trim())) return "Enter a price, such as 499 or 499.50.";
  if (Number(value) <= 0) return "Must be more than 0.";
  return Number(value) >= 1e8 ? "This price is too high." : undefined;
};

/** Counted as typed: spaces belong to a password. */
export const password: Check = (value) => {
  if (!value) return REQUIRED;
  return value.length < 10 ? "Use at least 10 characters." : undefined;
};

export const optional =
  (check: Check): Check =>
  (value) =>
    value.trim() ? check(value) : undefined;
