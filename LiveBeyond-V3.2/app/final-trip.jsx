"use client";
import { useEffect, useState } from "react";
import {
  SlidersHorizontal,
  ChevronRight,
  Plane,
  Plus,
  Hotel,
  CarFront,
  Bookmark,
  Download,
  Check,
  ArrowLeft,
  ExternalLink,
  Thermometer,
  Droplet,
  Umbrella,
} from "lucide-react";
import { photo, title, date, shift, forecastNotice } from "./ui";

function DailyWeather({ forecast }) {
  if (!forecast) return null;
  const { low, high, rain } = forecast;
  return (
    <div className="dayWeather" role="group" aria-label="Daily forecast">
      <div>
        <Thermometer aria-hidden="true" />
        <span>
          <small>Temperature</small>
          <strong>
            {low}–{high} °C
          </strong>
        </span>
      </div>
      {rain != null && (
        <div>
          <Droplet aria-hidden="true" />
          <span>
            <small>Precipitation chance</small>
            <strong>
              {rain}%{" "}
              <span className="rainTrack" aria-hidden="true">
                <i style={{ width: rain + "%" }} />
              </span>
            </strong>
          </span>
        </div>
      )}
      {rain >= 60 && (
        <span className="weatherAdvice">
          <Umbrella aria-hidden="true" />
          Consider an indoor backup.
        </span>
      )}
    </div>
  );
}
const icons = { Flights: Plane, Hotels: Hotel, "Car rental": CarFront };
export default function FinalTrip({
  t,
  p,
  r,
  edit,
  nav,
  save,
  addService,
  quickEdit,
  stored,
  review,
  payment = false,
  viewItinerary,
}) {
  const [editing, setEditing] = useState(Boolean(review && r.editingTrip));
  const [menu, setMenu] = useState(false);
  const [opening, setOpening] = useState(false);
  const [editError, setEditError] = useState("");
  async function openEditor() {
    if (opening) return;
    setOpening(true);
    setEditError("");
    try {
      await quickEdit(!live);
    } catch (e) {
      setEditError(e.message);
      setOpening(false);
    }
  }
  const [error, fail] = useState("");
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [!!review, payment]);
  const live = r.mode === "live",
    label = review
      ? live
        ? "Review your plan · Live estimates"
        : "Review your plan · Simulated prices"
      : live
        ? "Approved itinerary · Prices may change"
        : "Approved practice plan · Simulated prices";
  const amount = (n) =>
    new Intl.NumberFormat("en-US", {
      currency: r.currency,
      style: "currency",
      currencyDisplay: "code",
    }).format(n);
  const route =
    (t.flight === false
      ? t.hotel && !t.car
        ? "Hotel stay"
        : t.car
          ? "Rental at " + r.airport
          : "Destination guide"
      : r.origin + " → " + r.airport) +
    " · " +
    date(t.start) +
    " – " +
    date(shift(t.start, t.days - 1)) +
    ", " +
    shift(t.start, t.days - 1).slice(0, 4) +
    " · " +
    t.people +
    (t.people === 1 ? " traveler" : " travelers");
  const change =
    r.original !== r.airport
      ? (review ? "Proposed arrival at " : "You accepted ") +
        r.airport +
        " instead of " +
        r.original +
        ". Check the ground transfer to " +
        t.place +
        "."
      : "";
  const rows = Object.entries(r.offers).map(([key, v]) => ({
    key,
    v,
    lines: [
      key === "Hotels"
        ? r.stay.join(" to ")
        : key === "Car rental"
          ? r.rental + " · local time"
          : "",
      v.detail,
      v.return_name && "Return · " + v.return_name,
      v.return_detail,
    ].filter(Boolean),
  }));
  function weatherLine(i) {
    const w = r.weather?.days?.[shift(t.start, i)];
    if (!w) return "";
    return (
      w.low +
      "–" +
      w.high +
      " °C" +
      (w.rain == null ? "" : " · " + w.rain + "% chance of precipitation") +
      (w.rain >= 60 ? " · Consider an indoor backup." : "")
    );
  }
  const days = r.days.map((lines, i) => ({
    day: "Day " + (i + 1) + " · " + date(shift(t.start, i)),
    lines,
    forecast: r.weather?.days?.[shift(t.start, i)],
  }));
  const revising = Boolean(review && r.tripId);
  const before = review?.previous;
  const difference =
    revising && before?.currency === r.currency && !r.issues.length
      ? Number(r.total) - Number(before.total)
      : null;
  const priced = rows.length > 0 || +r.reserve > 0;
  const estimate = priced ? amount(r.total) : "Unpriced";
  const note =
    (r.reserve
      ? "Includes your group allowance of " +
        amount(r.reserve) +
        " for meals, activities and transfers."
      : "Meals, activities and transfers are excluded.") +
    " Nothing has been booked.";
  const events = r.events
    .filter((e) => e.tool !== "critic")
    .map((e) =>
      e.result
        .replace("Compared 1 options", "Found 1 option")
        .replace(
          "Provider unavailable.",
          live ? "Provider unavailable." : "Simulated provider failure.",
        ),
    );
  const simulation = r.simulation && !live && !review ? r.simulation : null;
  const receipt = simulation && (
    <div className="advisor">
      <small>Simulated flight booking</small>
      <strong>{simulation.reference}</strong>
      <p>Outbound · {simulation.outbound}</p>
      {simulation.inbound && <p>Return · {simulation.inbound}</p>}
      <p>Practice only. No airline reservation or ticket was issued.</p>
    </div>
  );
  const text = [
    "LiveBeyond · " + t.place,
    ...(r.tripId ? ["Trip ID · " + r.tripId] : []),
    ...Object.entries(r.bookingIds || {}).map(
      ([key, id]) => key + " · Simulated · " + id,
    ),
    label,
    ...(simulation
      ? [
          "Simulated flight booking · " + simulation.reference,
          "Practice only. No reservation, ticket or charge.",
        ]
      : []),
    route,
    change,
    ...rows.flatMap(({ key, v, lines }) => [
      "",
      key + " · " + v.name + " · " + amount(v.amount),
      ...lines,
    ]),
    "",
    "Group estimate · " + estimate,
    note,
    ...(!r.weather && t.include_weather
      ? [
          forecastNotice(t, stored ? "saved" : "missing"),
          "Seasonal guide · " + p.notes,
        ]
      : []),
    ...(r.weather
      ? [
          "Forecast retrieved " +
            r.weather.as_of +
            " · Open-Meteo https://open-meteo.com/",
        ]
      : []),
    ...days.flatMap(({ day, lines, forecast }, i) => [
      "",
      day,
      ...(forecast ? [weatherLine(i)] : []),
      ...lines.map(([line, url]) => line + (url ? " " + url : "")),
    ]),
    "",
    "Agent activity",
    ...events,
  ].join("\n");
  const saveActions = (
    <>
      {" "}
      <button
        className="primary"
        disabled={saving}
        onClick={async () => {
          if (stored) {
            nav("My trips");
            return;
          }
          try {
            setSaving(true);
            await save();
            fail("");
          } catch (e) {
            fail(e.message);
          } finally {
            setSaving(false);
          }
        }}
      >
        {stored ? (
          "View My trips"
        ) : (
          <>
            <Bookmark />{" "}
            {saving
              ? "Saving…"
              : r.version > 1
                ? "Save changes to trip"
                : "Save to My trips"}
          </>
        )}
      </button>
      {stored && (
        <small role="status" className="flex items-center gap-2">
          <Check aria-hidden="true" /> Saved in My trips on this device.
        </small>
      )}
      {error && !stored && (
        <p role="alert">{error} Download a copy to keep your itinerary.</p>
      )}
      <a
        className="pill"
        download={"LiveBeyond-" + t.start + ".txt"}
        href={"data:text/plain;charset=utf-8," + encodeURIComponent(text)}
      >
        <Download /> Download itinerary
      </a>
      {!stored && (
        <small>Saved copies keep this estimate on this device.</small>
      )}
    </>
  );
  if (payment)
    return (
      <main className="wrap workspace">
        <section className="panel tripFinish">
          <div
            className="finishBanner"
            style={{
              backgroundImage:
                "linear-gradient(90deg,#052d35ee,#052d3577),url(" +
                photo(p) +
                ")",
            }}
          >
            <b>3 / 3 · Payment · {live ? "Live estimate" : "Practice plan"}</b>
            <h1>{title(p)}</h1>
            {r.tripId && <p>Trip ID · {r.tripId}</p>}
            <p>{route}</p>
          </div>
          <div className="finishBody">
            <h2>Congratulations! Your itinerary is ready.</h2>
            <p>You’ve finalized your trip with LiveBeyond’s AI travel agent.</p>
            {receipt}
            <div className="advisor">
              <strong>Payments aren’t enabled yet.</strong>
              <p>No bookings have been made and you haven’t been charged.</p>
            </div>
            <div className="flex flex-wrap justify-between gap-2">
              <b>{live ? "Estimated group total" : "Simulated group total"}</b>
              <strong>{estimate}</strong>
            </div>
            <div className="flex flex-wrap gap-3">
              <button
                className="pill"
                onClick={() => {
                  setMenu(true);
                  viewItinerary();
                }}
              >
                Edit trip
              </button>
              <button className="primary" onClick={viewItinerary}>
                View itinerary
              </button>
              {saveActions}
            </div>
          </div>
        </section>
      </main>
    );
  return (
    <main
      className={
        "wrap workspace finalTrip" +
        (revising ? " review revising" : review ? " review" : "")
      }
    >
      <div className="crumb">
        <button onClick={() => nav("My trips")}>
          <ArrowLeft /> My trips
        </button>
        {review && (
          <button className="pill" disabled={review.busy} onClick={edit}>
            {r.quickEdit || (r.tripId && !r.editingTrip)
              ? "Cancel changes"
              : "Back to trip details"}
          </button>
        )}
      </div>
      <section
        className="banner"
        style={{
          backgroundImage:
            "linear-gradient(90deg,#052d35ee,#052d3544),url(" + photo(p) + ")",
        }}
      >
        <div>
          <b>
            {revising ? (
              live ? (
                "Live estimates"
              ) : (
                "Simulated prices"
              )
            ) : (
              <>
                {review ? "2 / 3 · " : <Check />} {label}
              </>
            )}
          </b>
          <h1>{title(p)}</h1>
          <div>{route}</div>
        </div>
      </section>
      <div className="studio">
        <div className="min-w-0">
          <section className="panel form">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2>
                {review
                  ? revising
                    ? "Edit itinerary"
                    : "Your recommended plan"
                  : "Your itinerary"}
              </h2>
              {revising && (
                <small className="break-all">Trip ID · {r.tripId}</small>
              )}
              {!review && (
                <button
                  className="pill on"
                  aria-expanded={menu}
                  disabled={opening || saving}
                  onClick={() => {
                    setEditError("");
                    setMenu(!menu);
                  }}
                >
                  {menu ? "Close editor" : "Edit trip"}
                </button>
              )}
            </div>
            {!revising && r.tripId && (
              <small className="block break-all">Trip ID · {r.tripId}</small>
            )}
            {!review && menu && (
              <section
                className="editChoices"
                aria-label="Trip editing options"
              >
                {r.tripId && !live && (
                  <button disabled={opening} onClick={openEditor}>
                    <Plane aria-hidden="true" />
                    <span>
                      <b>
                        {opening
                          ? "Opening options…"
                          : "Flights, hotels & rental cars"}
                      </b>
                    </span>
                    <ChevronRight aria-hidden="true" />
                  </button>
                )}
                <button disabled={opening} onClick={edit}>
                  <SlidersHorizontal aria-hidden="true" />
                  <span>
                    <b>
                      {r.tripId
                        ? "Update trip details"
                        : "Plan a new trip from this copy"}
                    </b>
                    <span>
                      Dates, travelers, budget and preferences.
                      {live
                        ? " Review details before refreshing live prices."
                        : ""}
                    </span>
                  </span>
                  <ChevronRight aria-hidden="true" />
                </button>
                {editError && (
                  <p role="alert" className="warn">
                    {editError}
                  </p>
                )}
              </section>
            )}
            {r.fallback && (
              <div className="warn" role="status">
                {r.fallback}
              </div>
            )}
            {receipt}
            {review && !revising && rows.length > 0 && (
              <p>
                {r.priority === "low cost"
                  ? "Lowest available total"
                  : r.priority === "convenience"
                    ? "Fewer stops and higher ratings"
                    : "Best value"}{" "}
                among compatible offers.
              </p>
            )}
            {review && r.issues.length > 0 && (
              <div className="warn">Approval paused. {r.issues.join(" ")}</div>
            )}
            {!rows.length && (
              <p>
                See your daily destination guide below. No services are priced.
              </p>
            )}
            {change && <div className="warn">{change}</div>}
            {review && !r.editingTrip && rows.length > 0 && (
              <button
                className="pill on"
                aria-expanded={editing}
                disabled={review.busy}
                onClick={() => setEditing(!editing)}
              >
                {editing ? "Done editing" : "Change selections"}
              </button>
            )}
            {rows.map(({ key, v, lines }) => {
              const Icon = icons[key];
              return (
                <div key={key} className="service">
                  <div className="tile">
                    <Icon />
                  </div>
                  <div className="grow min-w-0">
                    <small>
                      {key}
                      {r.bookingIds?.[key]
                        ? " · Simulated · " + r.bookingIds[key]
                        : revising && !before?.offers?.[key]
                          ? " · Added"
                          : revising
                            ? ""
                            : r.locks?.[key] != null
                              ? " · Locked"
                              : ""}
                    </small>
                    <b>{v.name}</b>
                    {lines.map((line, i) => (
                      <p key={i}>
                        {revising
                          ? line.replace(
                              /\b\d{4}-\d{2}-\d{2}\b/g,
                              (d) =>
                                date(d) +
                                (d.slice(0, 4) !== t.start.slice(0, 4)
                                  ? ", " + d.slice(0, 4)
                                  : ""),
                            )
                          : line}
                      </p>
                    ))}
                  </div>
                  <b>{amount(v.amount)}</b>
                  {review && editing && !r.bookingIds?.[key] && (
                    <div className="serviceActions">
                      <button
                        className={revising ? "pill" : "pill on"}
                        disabled={review.busy}
                        onClick={() => review.select(key)}
                      >
                        Change
                        <span className={revising ? "sr-only" : ""}>
                          {" "}
                          {key === "Flights"
                            ? "flight"
                            : key === "Hotels"
                              ? "hotel"
                              : "car rental"}
                        </span>
                      </button>
                      {r.editingTrip && (
                        <button
                          type="button"
                          className="removeService"
                          disabled={review.busy}
                          onClick={() => review.remove(key)}
                        >
                          Remove
                          <span className={revising ? "sr-only" : ""}>
                            {" "}
                            {key === "Flights"
                              ? "flight"
                              : key === "Hotels"
                                ? "hotel"
                                : "car rental"}
                          </span>
                        </button>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
            {review &&
              !live &&
              r.tripId &&
              (editing || !rows.length || !r.editingTrip) && (
                <AddServices
                  key={r.draft}
                  r={r}
                  add={review.add}
                  disabled={review.busy}
                />
              )}
            {stored && !review && !live && r.tripId && (
              <AddServices r={r} add={addService} />
            )}
            {review && Object.keys(r.removed || {}).length > 0 && (
              <div className="removedItems" role="status">
                {Object.entries(r.removed).map(([key, name]) => (
                  <div
                    className="flex flex-wrap items-center justify-between gap-2"
                    key={key}
                  >
                    <span>{name} removed</span>
                    <button
                      className="pill"
                      disabled={review.busy}
                      onClick={() => review.restore(key)}
                      aria-label={"Undo removal of " + key.toLowerCase()}
                    >
                      Undo
                    </button>
                  </div>
                ))}
                {live && (
                  <small>
                    Contact the provider for cancellations and refunds.
                  </small>
                )}
              </div>
            )}
            {review?.tip}
            {review?.dateInfo}
            <details>
              <summary>Agent activity</summary>
              {events.map((e, i) => (
                <p key={i}>{e}</p>
              ))}
              <p>
                {review
                  ? r.events.at(-1).result
                  : "Final checks passed. You approved this plan."}
              </p>
            </details>
          </section>
          <section className="panel itinerary">
            <h2>Day by day</h2>
            {r.weather ? (
              <p>
                Forecast for {Object.keys(r.weather.days).length} of {t.days}{" "}
                days · Retrieved {r.weather.as_of} UTC via{" "}
                <a
                  href="https://open-meteo.com/"
                  target="_blank"
                  rel="noreferrer"
                >
                  Open-Meteo
                </a>
                {Object.keys(r.weather.days).length < t.days &&
                  " · Weather is shown only for dates with forecast data."}
              </p>
            ) : (
              <p>
                {forecastNotice(t, stored ? "saved" : "missing")} Seasonal guide
                · {p.notes}
              </p>
            )}
            {days.map(({ day, lines, forecast }, i) => (
              <details key={day} open={i === 0}>
                <summary>{day}</summary>
                <DailyWeather forecast={forecast} />
                {lines.map(([line, url], j) => (
                  <p key={j}>
                    {line}{" "}
                    {url?.startsWith("https://") && (
                      <a href={url} target="_blank" rel="noreferrer">
                        Source ↗
                      </a>
                    )}
                  </p>
                ))}
              </details>
            ))}
          </section>
        </div>
        <aside>
          <section className="panel summary">
            <small>
              {r.issues?.length
                ? "Partial estimate"
                : live
                  ? "Estimated group total"
                  : "Simulated group total"}
            </small>
            <h2>{estimate}</h2>
            {priced && t.people > 1 && (
              <p>{amount(+r.total / t.people)} per traveler</p>
            )}
            {priced && t.budget > 0 && (
              <p>
                {amount(Math.abs(t.budget - r.total))}{" "}
                {t.budget < +r.total ? "over budget" : "left in your budget"}
              </p>
            )}
            {revising ? (
              <>
                {difference !== null && Number.isFinite(difference) && (
                  <strong className="priceDelta" role="status">
                    {Math.abs(difference) < 0.005
                      ? "No price change"
                      : amount(Math.abs(difference)) +
                        (difference > 0 ? " more" : " less")}
                  </strong>
                )}
                <small>
                  {+r.reserve
                    ? amount(r.reserve) +
                      " included for meals, activities and transfers."
                    : "Excludes meals, activities and transfers."}
                </small>
                <small>Approve, then save. No booking or charge.</small>
              </>
            ) : (
              <p>{note}</p>
            )}
            {review ? review.controls : <>{saveActions}</>}
          </section>
          {!review && live && (
            <section className="panel summary">
              <h3>Check current prices</h3>
              <p>Verify details and pay directly with each provider.</p>
              {Object.entries(r.links).map(
                ([key, url]) =>
                  url.startsWith("https://") && (
                    <a
                      key={key}
                      className="pill"
                      href={url}
                      target="_blank"
                      rel="noreferrer"
                    >
                      {key}
                      <ExternalLink />
                    </a>
                  ),
              )}
            </section>
          )}
        </aside>
      </div>
    </main>
  );
}

function AddServices({ r, add, disabled = false }) {
  const [service, choose] = useState("");
  const [busy, wait] = useState(false);
  const [error, fail] = useState("");
  const labels = {
    Flights: "flight",
    Hotels: "hotel",
    "Car rental": "rental car",
  };
  const missing = Object.keys(labels).filter(
    (k) => !r.offers[k] && !(r.draft && r.removed?.[k]),
  );
  if (!missing.length) return null;
  async function submit(e) {
    e.preventDefault();
    if (busy || disabled) return;
    const data = new FormData(e.currentTarget);
    const options =
      service === "Flights"
        ? {
            one_way: data.get("type") === "one",
            departure: data.get("departure"),
          }
        : service === "Hotels"
          ? { min_rating: Number(data.get("rating")) }
          : {};
    wait(true);
    fail("");
    try {
      await add(service, options);
    } catch (e) {
      fail(e.message);
      wait(false);
    }
  }
  return (
    <section className="addServices" aria-label="Add to trip">
      <div className="flex gap-2 flex-wrap">
        {missing.map((k) => (
          <button
            disabled={busy || disabled}
            key={k}
            aria-expanded={service === k}
            className={"pill" + (service === k ? " on" : "")}
            onClick={() => {
              choose(service === k ? "" : k);
              fail("");
            }}
          >
            <Plus size={16} aria-hidden="true" /> Add {labels[k]}
          </button>
        ))}
      </div>
      {service && (
        <form key={service} onSubmit={submit} className="grid gap-3 mt-3">
          {service === "Flights" && (
            <>
              <label>
                Flight type
                <select name="type">
                  <option value="round">Round trip</option>
                  <option value="one">One way</option>
                </select>
              </label>
              <label>
                Preferred departure
                <select name="departure">
                  {[
                    "flexible",
                    "morning",
                    "afternoon",
                    "evening",
                    "late night",
                  ].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
            </>
          )}
          {service === "Hotels" && (
            <label>
              Hotel guest rating
              <select name="rating">
                <option value="0">Flexible</option>
                {[3, 4, 4.5, 5].map((x) => (
                  <option key={x} value={x}>
                    {x} / 5 or higher
                  </option>
                ))}
              </select>
            </label>
          )}
          {service === "Car rental" && (
            <p>
              Pickup and return will follow the trip dates and available flight
              times.
            </p>
          )}
          {error && <p role="alert">{error}</p>}
          <button className="primary" disabled={busy || disabled}>
            {busy ? "Checking options…" : "Review addition"}
          </button>
        </form>
      )}
    </section>
  );
}
