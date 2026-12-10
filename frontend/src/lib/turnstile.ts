"use client";

import { useEffect, useRef, useState } from "react";

/**
 * Optional Cloudflare Turnstile human check, used only for requests that send data to AI (consent ticked) and only
 * when NEXT_PUBLIC_TURNSTILE_SITE_KEY is set at build time. Tokens are single-use (Cloudflare docs), so a token is
 * consumed by one request and the widget is reset. Explicit rendering per
 * https://developers.cloudflare.com/turnstile/get-started/client-side-rendering/.
 */
export const TURNSTILE_SITE_KEY = process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY ?? "";
const SCRIPT = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";

type TurnstileApi = {
  render: (el: HTMLElement, opts: Record<string, unknown>) => string;
  reset: (id: string) => void;
  remove: (id: string) => void;
};
declare global {
  interface Window {
    turnstile?: TurnstileApi;
  }
}

let loader: Promise<void> | null = null;
function loadScript(): Promise<void> {
  if (window.turnstile) return Promise.resolve();
  loader ??= new Promise<void>((resolve, reject) => {
    const s = document.createElement("script");
    s.src = SCRIPT;
    s.async = true;
    s.onload = () => resolve();
    s.onerror = () => {
      loader = null;
      reject(new Error("verification script failed to load"));
    };
    document.head.appendChild(s);
  });
  return loader;
}

export function useHumanCheck(active: boolean) {
  const enabled = active && TURNSTILE_SITE_KEY !== "";
  const [el, setEl] = useState<HTMLDivElement | null>(null);
  const widget = useRef<string | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!enabled || !el) return;
    let cancelled = false;
    loadScript()
      .then(() => {
        if (cancelled || !window.turnstile) return;
        widget.current = window.turnstile.render(el, {
          sitekey: TURNSTILE_SITE_KEY,
          callback: (t: string) => setToken(t),
          "expired-callback": () => setToken(null),
          "error-callback": () => setToken(null),
        });
      })
      .catch(() => setFailed(true));
    return () => {
      cancelled = true;
      if (widget.current && window.turnstile) window.turnstile.remove(widget.current);
      widget.current = null;
      setToken(null);
    };
  }, [enabled, el]);

  /** Take the current token for ONE request and reset the widget for the next one. */
  function consume(): string | undefined {
    const t = token ?? undefined;
    setToken(null);
    if (widget.current && window.turnstile) window.turnstile.reset(widget.current);
    return t;
  }

  return { enabled, attach: setEl, ready: !enabled || token !== null, failed, consume };
}
