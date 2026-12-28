import { describe, expect, it } from "vitest";
import {
  countryCode,
  email,
  fullMobile,
  mobile,
  mobileDigits,
  onlyAmount,
  onlyCountryCode,
  onlyName,
  optional,
  personName,
  phone,
  price,
  text,
  whole,
} from "./checks";

const INDIA = { country_code: "+91", mobile_digits: 10 };

describe("mobile numbers", () => {
  it.each([
    ["98765 43210", "9876543210"],
    ["+91 98765-43210", "9876543210"],
    ["919876543210", "9876543210"],
    ["9187654321", "9187654321"], // ten digits that happen to begin like the code
    ["98abc76", "9876"],
    ["", ""],
  ])("%s has the digits %s", (typed, digits) => {
    expect(mobileDigits(typed, INDIA)).toBe(digits);
  });

  it("is saved with the country code, or empty", () => {
    expect(fullMobile("98765 43210", INDIA)).toBe("+919876543210");
    expect(fullMobile("+919876543210", INDIA)).toBe("+919876543210");
    expect(fullMobile("abc", INDIA)).toBe("");
  });

  it("needs the exact number of digits", () => {
    expect(mobile(INDIA)("+919876543210")).toBeUndefined();
    expect(mobile(INDIA)("+9198765")).toBe("Enter 10 digits. You have 5.");
    expect(mobile(INDIA)("898989898989")).toBe("Enter 10 digits. You have 12.");
    expect(mobile(INDIA)("")).toBe("This is required.");
    expect(mobile({ country_code: "+971", mobile_digits: 9 })("+971501234567")).toBeUndefined();
  });
});

describe("what can be typed", () => {
  it("keeps names of every language and drops digits and symbols", () => {
    expect(onlyName("Asha2 P@tel<")).toBe("Asha Ptel");
    expect(onlyName("अंकित चौधरी")).toBe("अंकित चौधरी");
    expect(onlyName("Renée O'Neil-Smith Jr.")).toBe("Renée O'Neil-Smith Jr.");
  });

  it("keeps one dot and two decimals in a price", () => {
    expect(onlyAmount("49a9.509")).toBe("499.50");
    expect(onlyAmount("1.2.3")).toBe("1.23");
    expect(onlyAmount("₹1,999")).toBe("1999");
  });

  it("puts a plus in front of a country code", () => {
    expect(onlyCountryCode("91")).toBe("+91");
    expect(onlyCountryCode("+9x1")).toBe("+91");
    expect(onlyCountryCode("")).toBe("");
  });
});

describe("whether it is right", () => {
  it.each(["name@example.com", "a.b+c@mail.example.co.in"])("%s is an email address", (value) => {
    expect(email(value)).toBeUndefined();
  });

  it.each(["name", "name@", "name@example", "@example.com", "a@b..com", "a b@example.com", "a@b.c"])(
    "%s is not",
    (value) => {
      expect(email(value)).toMatch(/like name@example.com/);
    },
  );

  it("checks names, texts, numbers and prices", () => {
    expect(personName("Al")).toBeUndefined();
    expect(personName("A.")).toBe("Use at least 2 letters.");
    expect(personName("  ")).toBe("This is required.");
    expect(text(5)("12 A")).toBe("Use at least 5 characters.");
    expect(whole(5, 1440)("30")).toBeUndefined();
    expect(whole(5, 1440)("4")).toBe("Must be 5 or more.");
    expect(whole(5, 1440)("1441")).toBe("Must be 1440 or less.");
    expect(whole(5, 1440)("")).toBe("Enter a whole number.");
    expect(price("499.50")).toBeUndefined();
    expect(price("0")).toBe("Must be more than 0.");
    expect(price("499.")).toMatch(/such as 499/);
    expect(countryCode("+91")).toBeUndefined();
    expect(countryCode("+")).toMatch(/such as \+91/);
    expect(phone("12345")).toBe("Enter 7 to 15 digits.");
    expect(optional(phone)("")).toBeUndefined();
  });
});
