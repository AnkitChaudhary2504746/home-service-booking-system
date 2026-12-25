/** Turns the API's answers into messages a person can act on. */

type ValidationProblem = {
  loc: (string | number)[];
  msg: string;
  type: string;
  ctx?: Record<string, unknown>;
};

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    /** Messages for single form fields, by field name. */
    readonly fields: Record<string, string> = {},
    readonly suggestedTimes: string[] = [],
  ) {
    super(message);
  }
}

function describe({ type, msg, ctx = {} }: ValidationProblem): string {
  switch (type) {
    case "missing":
      return "This is required.";
    case "string_too_short":
    case "too_short":
      return ctx.min_length === 1 || ctx.actual_length === 0
        ? "This is required."
        : `Use at least ${ctx.min_length} characters.`;
    case "string_too_long":
    case "too_long":
      return `Use at most ${ctx.max_length} characters.`;
    case "greater_than":
      return `Must be more than ${ctx.gt}.`;
    case "greater_than_equal":
      return `Must be ${ctx.ge} or more.`;
    case "less_than_equal":
      return `Must be ${ctx.le} or less.`;
    case "int_parsing":
    case "int_from_float":
    case "int_type":
      return "Enter a whole number.";
    case "decimal_parsing":
    case "decimal_type":
      return "Enter a number.";
    case "decimal_max_places":
      return `Use at most ${ctx.decimal_places} decimals.`;
    case "date_from_datetime_parsing":
    case "datetime_from_date_parsing":
    case "datetime_parsing":
      return "Choose a date and time.";
    case "time_parsing":
      return "Enter a time.";
    case "value_error": {
      if (msg.includes("valid email")) return "Enter an email address like name@example.com.";
      const text = msg.replace(/^Value error, /, "");
      return `${text.charAt(0).toUpperCase()}${text.slice(1)}.`;
    }
    default:
      return `${msg}.`;
  }
}

export function toApiError(status: number, body: unknown): ApiError {
  const { detail, suggested_times } = (body ?? {}) as {
    detail?: string | ValidationProblem[];
    suggested_times?: string[];
  };
  if (Array.isArray(detail)) {
    const fields: Record<string, string> = {};
    for (const problem of detail) {
      const field = String(problem.loc[1] ?? "");
      fields[field] ??= describe(problem);
    }
    return new ApiError(status, "Please check the marked fields.", fields);
  }
  if (typeof detail === "string") {
    const message = /[.!?]$/.test(detail) ? detail : `${detail}.`;
    return new ApiError(status, message, {}, suggested_times);
  }
  return new ApiError(status, "Something went wrong on the server. Please try again.");
}

export function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong. Please try again.";
}
