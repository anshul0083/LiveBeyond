"use client";
import { scrollToTop } from "./ui";
import { useState } from "react";
import {
  ArrowLeft,
  Plane,
  Hotel,
  CarFront,
  Sparkles,
  MapPin,
  CalendarDays,
} from "lucide-react";
import {
  api,
  Field,
  Dates,
  Party,
  Modal,
  Airport,
  photo,
  title,
  shift,
  forecastNotice,
} from "./ui";
import Agent from "./agent";

export default function Workspace({
  t: inputs,
  initialReport,
  previous,
  editSource,
  submitEdit,
  cancelAddition,
  update,
  data,
  p,
  nav,
  chat,
  finish,
}) {
  const t = {
    flight: true,
    airlines: [],
    flex_days: 0,
    departure: "flexible",
    min_rating: 0,
    hotel: true,
    priority: "best value",
    mode: "demo",
    nearby: false,
    ...inputs,
  };
  if (!data.live && t.mode === "live") t.mode = "demo";
  const [airport, open] = useState(false),
    [busy, wait] = useState(false),
    [error, fail] = useState(""),
    [report, show] = useState(initialReport || null);
  const end = shift(t.start, t.days - 1),
    arrival = p.airports.find((a) => a.code === t.airport);
  const alternate = p.airports.find(
    (a) => a.code !== t.airport && a.code !== t.origin && a.km <= 250,
  );
  const same = t.flight && t.origin === t.airport;
  const any = t.flight || t.hotel || t.car;
  function edit(v) {
    fail("");
    if (v.flight === false && t.mode === "recovery") v.mode = "demo";
    update(v);
  }
  async function run(retry = false) {
    if (busy) return;
    wait(true);
    fail("");
    try {
      const airport = retry && t.mode === "live" ? alternate.code : t.airport;
      const trip = {
        ...t,
        airport,
        choices: {},
        airlines: t.flight ? t.airlines : [],
        flex_days: any ? t.flex_days : 0,
        one_way: t.flight && t.one_way,
        reserve: t.reserve || 0,
        pickup: t.car ? t.pickup || t.start : null,
        dropoff: t.car ? t.dropoff || end : null,
      };
      show(
        await (editSource ? submitEdit : (body) => api("agent", body))({
          trip,
          mode: t.mode,
          priority: t.priority,
          nearby: !!(
            t.flight &&
            alternate &&
            (retry ? t.mode !== "live" : t.nearby)
          ),
        }),
      );
      scrollToTop();
    } catch (e) {
      fail(e.message);
    } finally {
      wait(false);
    }
  }
  if (report)
    return (
      <Agent
        {...{
          t,
          p,
          report,
          previous,
          update,
          show,
          alternate: cancelAddition ? null : alternate,
          finish,
          busy,
          wait,
          error,
          fail,
          nav,
        }}
        retry={() => run(true)}
        back={() => {
          if (cancelAddition && (!editSource || initialReport))
            return cancelAddition();
          show(null);
          fail("");
          scrollToTop();
        }}
      />
    );
  return (
    <main className="wrap workspace">
      <div className="crumb">
        <button
          disabled={busy}
          onClick={editSource ? cancelAddition : () => nav("Discover")}
        >
          <ArrowLeft /> {editSource ? "Back to itinerary" : "Discover"}
        </button>
        <b>{editSource ? "Editing trip" : "1 / 3 · Trip details"}</b>
      </div>
      <section
        className="banner"
        style={{
          backgroundImage:
            "linear-gradient(90deg,#052d35ea,transparent),url(" +
            photo(p) +
            ")",
        }}
      >
        <div>
          <div className="overline">
            <MapPin />
            {p.city} · {p.country}
          </div>
          <h1>{title(p)}</h1>
        </div>
        <button className="pill" onClick={() => chat(true)}>
          <Sparkles /> Ask the guide
        </button>
      </section>
      <div className="studio">
        <form
          className="panel form"
          onSubmit={(e) => {
            e.preventDefault();
            run();
          }}
        >
          {editSource ? (
            <>
              <h2>Update trip details</h2>
              <small className="break-all">Trip ID · {editSource.tripId}</small>
            </>
          ) : (
            <>
              <h2>Make it yours</h2>
              <p>
                Set your preferences and we’ll put together your itinerary. You
                can edit it before approval.
              </p>
            </>
          )}
          <fieldset disabled={busy} className="form">
            <div className="fields">
              <Field label="Flight type">
                <select
                  value={!t.flight ? "skip" : t.one_way ? "one" : "round"}
                  onChange={(e) =>
                    edit({
                      flight: e.target.value !== "skip",
                      one_way: e.target.value === "one",
                    })
                  }
                >
                  <option value="round">Round trip</option>
                  <option value="one">One way</option>
                  <option value="skip">
                    Already booked or no flight needed
                  </option>
                </select>
              </Field>
              {t.flight && (
                <Field label="Preferred departure">
                  <select
                    value={t.departure}
                    onChange={(e) => edit({ departure: e.target.value })}
                  >
                    <option value="flexible">Flexible</option>
                    <option value="morning">Morning · 5 am – noon</option>
                    <option value="afternoon">Afternoon · noon – 5 pm</option>
                    <option value="evening">Evening · 5 pm – 10 pm</option>
                    <option value="late night">
                      Late night · 10 pm – 5 am
                    </option>
                  </select>
                </Field>
              )}
              <Field label="Hotel guest rating">
                <select
                  value={t.hotel ? t.min_rating : "skip"}
                  onChange={(e) =>
                    edit({
                      hotel: e.target.value !== "skip",
                      min_rating: Number(e.target.value) || 0,
                    })
                  }
                >
                  <option value="0">Flexible</option>
                  {[3, 4, 4.5, 5].map((n) => (
                    <option value={n} key={n}>
                      {n} / 5{n < 5 ? " or higher" : ""}
                    </option>
                  ))}
                  <option value="skip">
                    Already booked or no hotel needed
                  </option>
                </select>
              </Field>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={!!t.car}
                  onChange={(e) => edit({ car: e.target.checked })}
                />
                Rental car
              </label>
              {t.flight && (
                <details className="airlinePicker">
                  <summary>
                    Preferred airlines ·{" "}
                    {t.airlines.length
                      ? t.airlines
                          .map((code) => data.airlines?.[code])
                          .join(", ")
                      : "Any airline"}
                  </summary>
                  <small>
                    Choose one or more.{" "}
                    {t.mode === "live"
                      ? "Availability varies by route."
                      : "Routes, schedules and fares are fictional."}
                  </small>
                  <div className="servicePicks">
                    {Object.entries(data.airlines || {}).map(([code, name]) => (
                      <label key={code}>
                        <input
                          type="checkbox"
                          checked={t.airlines.includes(code)}
                          onChange={(e) =>
                            edit({
                              airlines: e.target.checked
                                ? [...t.airlines, code]
                                : t.airlines.filter((x) => x !== code),
                            })
                          }
                        />
                        {name}
                      </label>
                    ))}
                  </div>
                  {t.airlines.length > 0 && (
                    <button
                      type="button"
                      className="pill"
                      onClick={() => edit({ airlines: [] })}
                    >
                      Any airline
                    </button>
                  )}
                </details>
              )}
              {t.flight && (
                <div className="field">
                  <span>Flying from</span>
                  <button
                    type="button"
                    className="input flex justify-between"
                    onClick={() => open(true)}
                  >
                    {t.origin}
                    <Plane />
                  </button>
                </div>
              )}
              {(t.flight || t.car) && (
                <Field label={t.flight ? "Arrival airport" : "Rental airport"}>
                  <select
                    value={t.airport}
                    onChange={(e) => edit({ airport: e.target.value })}
                  >
                    {p.airports.map((a) => (
                      <option key={a.code} value={a.code}>
                        {a.name} · {a.km} km
                      </option>
                    ))}
                  </select>
                </Field>
              )}
              <Dates
                t={t}
                update={(v) => edit({ ...v, pickup: null, dropoff: null })}
              />
              {any && (
                <Field label="Date flexibility">
                  <select
                    value={t.flex_days}
                    onChange={(e) =>
                      edit({ flex_days: Number(e.target.value) })
                    }
                  >
                    <option value={0}>Exact dates</option>
                    {[1, 3, 7].map((n) => (
                      <option key={n} value={n}>
                        ±{n} {n === 1 ? "day" : "days"}
                      </option>
                    ))}
                  </select>
                </Field>
              )}
              {any && t.flex_days > 0 && (
                <small className="self-center">
                  We’ll check nearby dates for a lower group total, keeping your
                  trip length.{" "}
                  {t.mode === "live"
                    ? "The six-request limit may leave some or all dates unchecked."
                    : ""}
                </small>
              )}
              <Party t={t} data={data} update={edit} />
              <Field label="Dining preference">
                <select
                  value={t.diet}
                  onChange={(e) => edit({ diet: e.target.value })}
                >
                  {data.diets.map((d) => (
                    <option key={d}>{d}</option>
                  ))}
                </select>
              </Field>
              <Field label="Total group budget">
                <input
                  type="number"
                  min="1"
                  step={t.currency === "JPY" ? 1 : 0.01}
                  placeholder="Optional"
                  value={t.budget ?? ""}
                  onChange={(e) =>
                    edit({ budget: e.target.value ? +e.target.value : null })
                  }
                />
              </Field>
              <Field label="Currency">
                <select
                  value={t.currency}
                  onChange={(e) => edit({ currency: e.target.value })}
                >
                  {data.currencies.map((d) => (
                    <option key={d}>{d}</option>
                  ))}
                </select>
              </Field>
              <Field label="Meals, activities and transfers">
                <input
                  type="number"
                  min="0"
                  step={t.currency === "JPY" ? 1 : 0.01}
                  placeholder="Optional group allowance"
                  value={t.reserve ?? ""}
                  onChange={(e) =>
                    edit({ reserve: e.target.value ? +e.target.value : null })
                  }
                />
              </Field>
              {any && (
                <Field label="Optimize for">
                  <select
                    value={t.priority}
                    onChange={(e) => edit({ priority: e.target.value })}
                  >
                    <option value="best value">Best value</option>
                    <option value="low cost">Lowest cost</option>
                    <option value="convenience">
                      Fewer stops and higher ratings
                    </option>
                  </select>
                </Field>
              )}
            </div>
            {same && (
              <p className="warn">
                Choose a different departure airport or skip flights.
              </p>
            )}
            {t.flight && alternate && (
              <label className="check">
                <input
                  type="checkbox"
                  checked={t.nearby}
                  onChange={(e) => edit({ nearby: e.target.checked })}
                />
                Try {alternate.name} if the flight search fails ({alternate.km}{" "}
                km away)
              </label>
            )}
            {t.car && (
              <>
                <b>Rental at {t.airport} · Local time · Driver age 30</b>
                <div className="fields">
                  {["pickup", "dropoff"].map((k, i) => (
                    <div className="grid gap-2" key={k}>
                      <Field label={i ? "Return date" : "Pickup date"}>
                        <input
                          required
                          type="date"
                          min={t.start}
                          max={end}
                          value={t[k] || (i ? end : t.start)}
                          onChange={(e) => edit({ [k]: e.target.value })}
                        />
                      </Field>
                      <Field label={i ? "Return time" : "Pickup time"}>
                        <input
                          required
                          type="time"
                          value={t[k + "_time"] ?? "10:00"}
                          onChange={(e) =>
                            edit({ [k + "_time"]: e.target.value })
                          }
                        />
                      </Field>
                    </div>
                  ))}
                </div>
              </>
            )}
            <Field label="Search mode">
              <select
                disabled={!!editSource}
                value={t.mode}
                onChange={(e) => edit({ mode: e.target.value })}
              >
                <option value="demo">Practice with sample offers</option>
                {data.live && (
                  <option value="live">Live prices via SerpApi</option>
                )}
                <option value="recovery" disabled={!t.flight}>
                  Practice a failed flight search
                </option>
              </select>
            </Field>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={!!t.include_weather}
                onChange={(e) => edit({ include_weather: e.target.checked })}
              />
              Include free weather forecast
            </label>
            <small>
              {forecastNotice(t)}{" "}
              {t.mode === "live"
                ? "Up to 6 free-plan searches. We keep 50 in reserve and switch to sample prices if the free allowance cannot be verified. No bookings."
                : "Travel prices are simulated. No paid searches or bookings."}
            </small>
            <button className="primary w-full" disabled={busy || same}>
              <Sparkles />
              {busy
                ? "Planning your trip…"
                : editSource
                  ? "Review changes"
                  : window.cloudRequest ? "Plan my trip" : "Plan with AI"}
            </button>
          </fieldset>
          {error && (
            <div className="warn" role="alert">
              {error}
            </div>
          )}
        </form>
        <aside>
          <section className="panel summary">
            <h3>Before you go</h3>
            <b>
              <CalendarDays /> Best months
            </b>
            <p>{p.months.map((x) => x.slice(0, 3)).join(" · ")}</p>
            <p>{p.notes}</p>
            {t.flight && (
              <>
                <b>
                  <MapPin /> Getting there
                </b>
                <p>{arrival.transfer}</p>
              </>
            )}
            <b>How we compare</b>
            <p>
              We check matching offers against your budget after setting aside
              your allowance. Best value balances price, stops and hotel
              ratings.
            </p>
          </section>
        </aside>
      </div>
      {airport && (
        <Modal name="Departure airport" close={() => open(false)}>
          <Airport
            onPick={(origin) => {
              edit({ origin });
              open(false);
            }}
          />
        </Modal>
      )}
    </main>
  );
}
