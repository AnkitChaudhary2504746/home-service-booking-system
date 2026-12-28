import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../api/client";
import { session } from "../api/session";
import type { AdminToken } from "../api/types";
import { email as emailCheck, onlyEmail } from "../lib/checks";
import { Field, Form } from "../ui/Form";
import { useChecks } from "../ui/useChecks";
import { Button } from "../ui/parts";
import { Logo } from "./Logo";

export function Login() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const logIn = useMutation({
    mutationFn: () =>
      api<AdminToken>("POST", "/auth/login", {
        body: new URLSearchParams({ username: email.trim(), password }),
      }),
    onSuccess: session.start,
  });
  const checks = useChecks({ email: emailCheck(email) });

  return (
    <main className="login">
      <title>Log in | Admin</title>
      <div className="login-ticket">
        <div className="ticket-head">
          <Logo />
          <h1>Admin log in</h1>
          <p>Bookings, providers and customers in one place.</p>
        </div>
        <div className="ticket-tear" aria-hidden />
        <Form onSubmit={() => checks.pass() && logIn.mutate()} error={logIn.error}>
          {session.hasEnded() && !logIn.error && (
            <p className="note" role="status">
              Your login has ended. Log in again to go on where you were.
            </p>
          )}
          <Field label="Email" {...checks.at("email")}>
            {(props) => (
              <input
                {...props}
                type="email"
                name="username"
                autoComplete="username"
                autoFocus
                required
                value={email}
                onChange={(event) => setEmail(onlyEmail(event.target.value))}
              />
            )}
          </Field>
          <Field label="Password">
            {(props) => (
              <input
                {...props}
                type="password"
                name="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
              />
            )}
          </Field>
          <Button
            type="submit"
            look="main"
            busy={logIn.isPending}
            disabled={!email.trim() || !password}
          >
            Log in
          </Button>
        </Form>
      </div>
    </main>
  );
}
