import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";
import { useGet, useSettings } from "../../api/hooks";
import type { AvailableSlots } from "../../api/types";
import {
  addDays,
  clockLabel,
  clockOf,
  type Day,
  dayAndMonth,
  dayOf,
  friendlyDay,
  nowIn,
  timeLabel,
  weekdayName,
} from "../../lib/time";
import { Loaded } from "../../ui/parts";

type Props = {
  /** Where the free times come from: a service, or a booking that moves. */
  path: string;
  /** The chosen moment, such as "2027-01-04T10:00". Empty when nothing is chosen. */
  value: string;
  onChange: (moment: string) => void;
  /** Times the server suggested after the wanted one was taken. */
  suggestions?: string[];
  /** Lets the admin type a time that is not in the list. The server still checks it. */
  allowTyping?: boolean;
};

/** Choose a day, then one of the times that are really free on it. */
export function SlotPicker({ path, value, onChange, suggestions = [], allowTyping }: Props) {
  const settings = useSettings();
  const today = dayOf(nowIn(settings.timezone));
  const lastDay = addDays(today, settings.booking_days_ahead);
  const [day, setDay] = useState<Day>(value ? dayOf(value) : today);
  const [firstDay, setFirstDay] = useState<Day>(day < addDays(today, 7) ? today : day);
  const slots = useGet<AvailableSlots>(`${path}/available-slots`, { date: day });

  const chosenDay = value && dayOf(value);
  const show = (next: Day) => {
    setDay(next);
    if (next < firstDay || next > addDays(firstDay, 6)) setFirstDay(next);
  };
  const turn = (days: number) => {
    const next = addDays(firstDay, days) < today ? today : addDays(firstDay, days);
    setFirstDay(next);
    setDay(next);
  };

  return (
    <div className="slots">
      {suggestions.length > 0 && (
        <div className="note">
          <p>These times are still free:</p>
          <div className="slot-times">
            {suggestions.map((moment) => (
              <button
                key={moment}
                type="button"
                aria-pressed={value.slice(0, 16) === moment.slice(0, 16)}
                onClick={() => {
                  show(dayOf(moment));
                  onChange(moment.slice(0, 16));
                }}
              >
                {friendlyDay(dayOf(moment), today)} {timeLabel(moment)}
              </button>
            ))}
          </div>
        </div>
      )}
      <div className="slot-days">
        <button
          type="button"
          className="icon-button"
          disabled={firstDay <= today}
          onClick={() => turn(-7)}
        >
          <ChevronLeft aria-hidden />
          <span className="visually-hidden">Earlier days</span>
        </button>
        {Array.from({ length: 7 }, (_, index) => addDays(firstDay, index)).map((item) => (
          <button
            key={item}
            type="button"
            className="slot-day"
            aria-pressed={item === day}
            disabled={item > lastDay}
            onClick={() => setDay(item)}
          >
            <span>{item === today ? "Today" : weekdayName(item)}</span>
            <strong>{dayAndMonth(item)}</strong>
          </button>
        ))}
        <button
          type="button"
          className="icon-button"
          disabled={addDays(firstDay, 7) > lastDay}
          onClick={() => turn(7)}
        >
          <ChevronRight aria-hidden />
          <span className="visually-hidden">Later days</span>
        </button>
      </div>
      <Loaded query={slots} rows={2}>
        {(data) =>
          data.slots.length > 0 ? (
            <div className="slot-times" role="group" aria-label="Free times">
              {data.slots.map(({ starts_at }) => (
                <button
                  key={starts_at}
                  type="button"
                  aria-pressed={value.slice(0, 16) === starts_at.slice(0, 16)}
                  onClick={() => onChange(starts_at.slice(0, 16))}
                >
                  {timeLabel(starts_at)}
                </button>
              ))}
            </div>
          ) : (
            <p className="slot-none">Nobody is free on this day. Try another one.</p>
          )
        }
      </Loaded>
      <div className="slot-more">
        <label>
          Another date
          <input
            type="date"
            min={today}
            max={lastDay}
            value={day}
            onChange={({ target }) =>
              target.value >= today && target.value <= lastDay && show(target.value)
            }
          />
        </label>
        {allowTyping && (
          <label>
            Another time
            <input
              type="time"
              value={chosenDay === day ? clockOf(value) : ""}
              onChange={(event) => onChange(event.target.value && `${day}T${event.target.value}`)}
            />
          </label>
        )}
      </div>
      <p className="slot-chosen" aria-live="polite">
        {value
          ? `Chosen: ${friendlyDay(dayOf(value), today)}, ${clockLabel(clockOf(value))}`
          : "No time chosen yet."}
      </p>
    </div>
  );
}
