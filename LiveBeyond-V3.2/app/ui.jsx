"use client";
import { useState as state, useEffect, useRef } from "react";
import {
  Compass,
  Heart,
  MapPin,
  PlaneTakeoff,
  Plane,
  Trash2,
  CalendarDays,
  Users,
  Search,
  ArrowRight,
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  Check,
  Sparkles,
  SlidersHorizontal,
  X,
  Send,
  Hotel,
  CarFront,
  Globe2,
  BriefcaseBusiness,
  Sun,
  ExternalLink,
  Clock3,
  Plus,
  Minus,
  Bookmark,
  Route,
} from "lucide-react";
export function scrollToTop() {
  const viewport = document.getElementById("cloud-viewport");
  (viewport || window).scrollTo(0, 0);
}

export async function api(path, body) {
  if (window.cloudRequest) return window.cloudRequest(path,body);
  const r = await fetch(
    "/api/" + path,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {},
  );
  const data = await r.json();
  if (!r.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Unable to load. Please check your trip details.",
    );
  return data;
}
export function shift(d, n) {
  return new Date(Date.parse(d + "T12:00:00Z") + 86400000 * n)
    .toISOString()
    .slice(0, 10);
}
export function date(d) {
  return new Date(d + "T12:00:00").toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
  });
}
export function today() {
  const d = new Date();
  return new Date(+d - d.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 10);
}
export function forecastNotice(t, context = "form") {
  if (!t.include_weather)
    return context === "form" ? "Seasonal guidance only." : "";
  const now = today(),
    through = shift(now, 15);
  const format = (d) =>
    new Date(d + "T12:00:00").toLocaleDateString("en-US", {
      month: "short",
      day: "numeric",
      year: "numeric",
    });
  if (t.start > through)
    return (
      "Your trip is beyond the 16-day forecast window. Check again around " +
      format(shift(t.start, -15)) +
      " for the first day’s forecast."
    );
  if (shift(t.start, t.days - 1) < now) return "These dates have passed.";
  if (context === "saved")
    return "This saved itinerary has no forecast. Edit the trip and plan again to check the latest weather.";
  if (context === "missing")
    return "We couldn’t load the forecast for these dates. You can try again later.";
  if (shift(t.start, t.days - 1) > through)
    return (
      "Only part of your trip is in the forecast window. Daily weather may be available through " +
      format(through) +
      "."
    );
  return "One free Open-Meteo lookup for your trip dates.";
}
export function photo(p) {
  return window.cloudRequest ? "photo-"+p.id+".jpg" : "/api/photo/" + p.id;
}
export function title(p) {
  return p.name.replace("Caribbean · ", "");
}
export function Field({ label, children }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
    </label>
  );
}
export function Modal({ name, close, children, side = false }) {
  const ref = useRef();
  useEffect(() => {
    let d = ref.current;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      aria-label={name}
      ref={ref}
      className={side ? "side" : ""}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="inside">
        <div className="flex items-center justify-between gap-2">
          <h2>{name}</h2>
          <button className="circle" onClick={close} aria-label="Close">
            <X />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
export function Airport({ onPick }) {
  const [q, set] = state(""),
    [a, list] = state([]);
  useEffect(() => {
    let active = true;
    const timer = setTimeout(
      () =>
        api("airports?q=" + encodeURIComponent(q)).then(
          (r) => active && list(r),
        ),
      120,
    );
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [q]);
  return (
    <>
      <input
        autoFocus
        placeholder="City, airport or code"
        value={q}
        onChange={(e) => set(e.target.value)}
      />
      <div className="airport">
        {a.map((x) => (
          <button key={x.code} onClick={() => onPick(x.code)}>
            <b>{x.code}</b> {x.city} · {x.name}
          </button>
        ))}
        {!a.length && <p>Search by city or airport code.</p>}
      </div>
    </>
  );
}
export function Party({ t, update, data }) {
  return (
    <>
      <Field label="Travel style">
        <select
          value={t.party}
          onChange={(e) =>
            update({
              party: e.target.value,
              people: { Couple: 2, Solo: 1 }[e.target.value] || 4,
            })
          }
        >
          {data.parties.map((v) => (
            <option key={v}>{v}</option>
          ))}
        </select>
      </Field>
      <Field label="Travelers">
        <select
          disabled={["Couple", "Solo"].includes(t.party)}
          value={t.people}
          onChange={(e) => update({ people: +e.target.value })}
        >
          {Array.from({ length: 12 }, (_, i) => i + 1)
            .filter((i) => i > 1 || t.party === "Solo")
            .map((n) => (
              <option key={n}>{n}</option>
            ))}
        </select>
      </Field>
    </>
  );
}
export function Dates({ t, update }) {
  return (
    <>
      <Field label="Trip start">
        <input
          type="date"
          min={today()}
          value={t.start}
          onChange={(e) => e.target.value && update({ start: e.target.value })}
        />
      </Field>
      <Field label="Length of trip">
        <select
          value={t.days}
          onChange={(e) => update({ days: +e.target.value })}
        >
          {[2, 3, 4, 5, 6, 7].map((n) => (
            <option key={n} value={n}>
              {n} days
            </option>
          ))}
        </select>
      </Field>
    </>
  );
}
