import type { ComponentProps } from "react";
import { useSettings } from "../api/hooks";
import { fullMobile, mobileDigits } from "../lib/checks";

type Props = Omit<ComponentProps<"input">, "value" | "onChange" | "type"> & {
  /** The whole number, such as "+919876543210". */
  value: string;
  onChange: (number: string) => void;
};

/** The country code is fixed in front, and only digits can be typed. Both rules are in Settings. */
export function MobileInput({ value, onChange, ...props }: Props) {
  const rules = useSettings();
  const change = (text: string) => {
    // A number from before this rule can be longer. It is shown as it is, and can only get shorter.
    const most = Math.max(rules.mobile_digits, mobileDigits(value, rules).length);
    onChange(fullMobile(mobileDigits(text, rules).slice(0, most), rules));
  };
  return (
    <div className="with-prefix">
      <span aria-hidden>{rules.country_code}</span>
      <input
        {...props}
        type="tel"
        inputMode="numeric"
        autoComplete="off"
        placeholder={`${rules.mobile_digits} digits`}
        value={mobileDigits(value, rules)}
        onChange={(event) => change(event.target.value)}
      />
    </div>
  );
}
