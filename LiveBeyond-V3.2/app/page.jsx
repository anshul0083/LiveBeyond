"use client";
import { scrollToTop } from "./ui";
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
import FinalTrip from "./final-trip";
import Workspace from "./workspace";

import {
  api,
  shift,
  date,
  today,
  photo,
  title,
  Field,
  Modal,
  Airport,
  Party,
  Dates,
} from "./ui";
function Guide({ t, places, p, close }) {
  const [id, choose] = state(p.id),
    [q, set] = state(""),
    [busy, wait] = state(false),
    [messages, log] = state([]);
  const dest = places.find((x) => x.id === id),
    end = useRef();
  useEffect(() => {
    end.current?.scrollIntoView();
  }, [messages, busy]);
  async function send(text) {
    if (!text.trim() || busy) return;
    wait(true);
    set("");
    log((m) => [...m, { user: text }]);
    try {
      const reply = await api("guide", {
        question: text,
        t: {
          ...t,
          place: dest.name,
          airport: dest.name === t.place ? t.airport : dest.airports[0].code,
        },
      });
      log((m) => [...m, reply]);
    } catch {
      log((m) => [...m, { answer: "Unable to reach the guide. Try again." }]);
    } finally {
      wait(false);
    }
  }
  return (
    <Modal side name="Travel Guide" close={close}>
      <select
        aria-label="Guide destination"
        value={id}
        disabled={busy}
        onChange={(e) => {
          choose(+e.target.value);
          log([]);
        }}
      >
        {places.map((x) => (
          <option key={x.id} value={x.id}>
            {title(x)}
          </option>
        ))}
      </select>
      <div className="thread">
        <div className="answer">
          <Sparkles /> What would you like to know about {title(dest)}?
        </div>
        {messages.map((m, i) => (
          <div key={i} className={m.user ? "question" : "answer"}>
            {m.user || m.answer}
            {m.sources?.length > 0 && (
              <details>
                <summary>Sources</summary>
                {m.sources.map((s, j) => (
                  <p key={j}>
                    [{j + 1}]{" "}
                    {s.url.startsWith("https://") ? (
                      <a target="_blank" rel="noreferrer" href={s.url}>
                        {s.title}
                      </a>
                    ) : (
                      s.title
                    )}
                  </p>
                ))}
              </details>
            )}
          </div>
        ))}
        {busy && <p>Checking the destination guide…</p>}
        <div ref={end} />
      </div>
      <div className="flex flex-wrap gap-2">
        {[
          "Things to do",
          "Dining options",
          "Getting there",
          "When to visit",
        ].map((x) => (
          <button
            key={x}
            disabled={busy}
            className="pill"
            onClick={() =>
              send(x === "Getting there" ? "How do I get there?" : x + "?")
            }
          >
            {x}
          </button>
        ))}
      </div>
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          send(q);
        }}
      >
        <input
          placeholder="Ask a travel question…"
          maxLength={400}
          value={q}
          onChange={(e) => set(e.target.value)}
        />
        <button aria-label="Send" disabled={busy} className="primary">
          <Send />
        </button>
      </form>
      <small>
        Uses destination guides. Leave out personal and payment details.
      </small>
    </Modal>
  );
}
const order = [12, 2, 5, 14, 4, 7, 3, 0, 1, 13, 6, 11, 9, 8, 10];
const defaults = {
  origin: "PHX",
  party: "Couple",
  people: 2,
  days: 5,
  diet: "No preference",
  currency: "USD",
  car: false,
  choices: {},
  one_way: false,
};
function tripApi(action, fields = {}) {
  let device = localStorage.lbDevice;
  if (!device) {
    device = Array.from(crypto.getRandomValues(new Uint8Array(32)), (b) =>
      b.toString(16).padStart(2, "0"),
    ).join("");
    localStorage.lbDevice = device;
  }
  return api("trips/" + action, { device, ...fields });
}
export default function Home() {
  const [data, load] = state(),
    [error, fail] = state(""),
    [page, go] = state("Discover"),
    [slide, show] = state(0),
    [tab, filter] = state("All"),
    [modal, open] = state(""),
    [where, setWhere] = state(""),
    [month, setMonth] = state(""),
    [cap, limit] = state(""),
    [saved, save] = state([]),
    [trips, store] = state([]),
    [tripError, setTripError] = state(""),
    [addition, setAddition] = state(null),
    [t, change] = state(defaults),
    [guide, chat] = state(false),
    [payment, showPayment] = state(false),
    [finalTrip, setFinalTrip] = state(null);
  const close = () => open(""),
    update = (x) => change((a) => ({ ...a, ...x }));
  useEffect(() => {
    api("places")
      .then(load)
      .catch(() => fail("Cannot reach the V3.2 service."));
    update({ start: shift(today(), 7) });
    save(JSON.parse(localStorage.lbSaved || "[]"));
    refreshTrips();
  }, []);
  if (!data) return <main className="loading">{error || "LiveBeyond"}</main>;
  const places = order.map((i) => data.places[i]),
    hero = data.places[[7, 12, 11, 0][slide]],
    current = data.places.find((p) => p.name === t.place),
    list = places.filter(
      (p) =>
        (page !== "Saved" || saved.includes(p.id)) &&
        (tab === "All" || p.region === tab) &&
        (!month || p.months.includes(month)) &&
        (!cap || p.daily <= +cap) &&
        (!where ||
          [p.name, p.city, p.country]
            .join(" ")
            .toLowerCase()
            .includes(where.toLowerCase().trim())),
    );
  function toggle(id) {
    const next = saved.includes(id)
      ? saved.filter((i) => i !== id)
      : [...saved, id];
    save(next);
    localStorage.lbSaved = JSON.stringify(next);
  }
  function clear() {
    setWhere("");
    filter("All");
    setMonth("");
    limit("");
  }
  async function refreshTrips() {
    const legacy = JSON.parse(localStorage.lbTrips || "[]");
    try {
      const current = await tripApi("list");
      store([...current, ...legacy]);
      setTripError("");
    } catch (e) {
      store((previous) => (previous.length ? previous : legacy));
      setTripError(e.message);
    }
  }
  function nav(x) {
    if (x === "My trips") refreshTrips();
    clear();
    go(x);
    scrollToTop();
  }
  function start(p, trip) {
    setAddition(null);
    setFinalTrip(trip?.snapshot || null);
    if (trip) {
      const { snapshot, ...inputs } = trip;
      trip = inputs;
    }
    change(
      trip || {
        ...defaults,
        start: t.start,
        days: t.days,
        origin: t.origin,
        party: t.party,
        people: t.people,
        place: p.name,
        airport: p.airports[0].code,
      },
    );
    showPayment(false);
    nav("Plan");
  }
  async function keep(snapshot) {
    const saved = await tripApi("save", { token: snapshot.saveToken });
    store((old) => [
      saved,
      ...old.filter((x) => x.snapshot?.tripId !== snapshot.tripId),
    ]);
  }
  const stored =
    finalTrip &&
    trips.some((x) =>
      finalTrip.tripId
        ? x.snapshot?.tripId === finalTrip.tripId &&
          x.snapshot?.version === finalTrip.version
        : x.snapshot?.created === finalTrip.created,
    );
  async function beginEdit(quick = false) {
    if (!finalTrip.tripId) return start(current, t);
    const source = {
      tripId: finalTrip.tripId,
      version: finalTrip.version,
      token: stored ? null : finalTrip.saveToken,
    };
    const report = quick ? await tripApi("edit", source) : null;
    setAddition({ source, report, previous: finalTrip, inputs: t });
    change({
      ...t,
      mode: finalTrip.mode === "live" ? "live" : "demo",
      nearby: false,
    });
    setFinalTrip(null);
    showPayment(false);
    scrollToTop();
  }
  async function addService(service, preferences) {
    const { tripId, version } = finalTrip;
    const report = await tripApi("add", {
      tripId,
      version,
      service,
      ...preferences,
    });
    const field = { Flights: "flight", Hotels: "hotel", "Car rental": "car" }[
      service
    ];
    setAddition({ report, previous: finalTrip, inputs: t });
    change({ ...t, ...preferences, [field]: true, mode: "demo", flex_days: 0 });
    setFinalTrip(null);
  }
  async function removeTrip(x) {
    try {
      if (x.snapshot?.tripId) {
        const { tripId, version } = x.snapshot;
        await tripApi("delete", { tripId, version });
      } else {
        localStorage.lbTrips = JSON.stringify(
          trips.filter((v) => v !== x && !v.snapshot?.tripId),
        );
      }
      store((old) => old.filter((v) => v !== x));
    } catch (e) {
      setTripError(e.message);
    }
  }
  const tabs = ["Discover", "My trips", "Saved"];
  return (
    <>
      <header>
        <div className="wrap bar">
          <button className="logo" onClick={() => nav("Discover")}>
            <Compass size={31} strokeWidth={1.9} />
            LiveBeyond
          </button>
          <nav>
            {tabs.map((x, i) => {
              const I = [Globe2, BriefcaseBusiness, Heart][i];
              return (
                <button
                  className={
                    page === x || (page === "Plan" && i === 1) ? "active" : ""
                  }
                  key={x}
                  onClick={() => nav(x)}
                >
                  <I />
                  {x}
                  {i === 2 && !!saved.length && <small>{saved.length}</small>}
                </button>
              );
            })}
          </nav>
          <button className="ai" onClick={() => chat(true)}>
            <Sparkles /> Travel Guide
          </button>
        </div>
      </header>
      {page === "Plan" && finalTrip ? (
        <FinalTrip
          t={t}
          p={current}
          r={finalTrip}
          payment={payment}
          viewItinerary={() => showPayment(false)}
          edit={() => beginEdit()}
          quickEdit={beginEdit}
          nav={nav}
          save={() => keep(finalTrip)}
          addService={addService}
          stored={stored}
        />
      ) : page === "Plan" ? (
        <Workspace
          initialReport={addition?.report}
          previous={addition?.previous}
          editSource={addition?.source}
          submitEdit={(request) =>
            tripApi("edit", { ...addition.source, request })
          }
          cancelAddition={
            addition
              ? () =>
                  start(current, {
                    ...addition.inputs,
                    snapshot: addition.previous,
                  })
              : null
          }
          finish={(trip, snapshot) => {
            setAddition(null);
            change(trip);
            setFinalTrip(snapshot);
            showPayment(
              !Object.keys(snapshot.removed || {}).length &&
                Object.keys(snapshot.offers).length > 0,
            );
          }}
          {...{
            t,
            update,
            change,
            data,
            p: current,
            keep,
            nav,
            chat,
          }}
        />
      ) : (
        <main className="wrap">
          {page === "Discover" && (
            <>
              <section
                className="hero"
                style={{
                  backgroundImage:
                    "linear-gradient(90deg,rgba(3,34,41,.73),rgba(0,24,35,.06) 80%),linear-gradient(0deg,#041f3077,transparent 50%),url(" +
                    photo(hero) +
                    ")",
                }}
              >
                <div className="hero-copy">
                  <div className="overline">
                    <strong className="hero-brand">
                      <Compass aria-hidden="true" />
                      LiveBeyond
                    </strong>
                    <span /> Life is bigger than your routine.
                  </div>
                  <h1>
                    Where to <em>next?</em>
                  </h1>
                  <p>
                    Choose a destination. Compare your travel options.
                  </p>
                </div>
                <div className="slide">
                  <button onClick={() => start(hero)}>
                    <MapPin />
                    {title(hero)}, {hero.country}
                  </button>
                  {[-1, 1].map((n) => (
                    <button
                      className="circle"
                      key={n}
                      aria-label={
                        n === 1 ? "Next destination" : "Previous destination"
                      }
                      onClick={() => show((slide + n + 4) % 4)}
                    >
                      {n === 1 ? <ChevronRight /> : <ChevronLeft />}
                    </button>
                  ))}
                </div>
              </section>
              <form
                className="finder"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (where && list.length === 1) start(list[0]);
                  else
                    document
                      .getElementById("collection")
                      .scrollIntoView({ behavior: "smooth" });
                }}
              >
                <button type="button" onClick={() => open("Departure airport")}>
                  <PlaneTakeoff />
                  <span>
                    <small>From</small>
                    {t.origin}
                  </span>
                </button>
                <label>
                  <MapPin />
                  <span>
                    <small>Where to?</small>
                    <input
                      value={where}
                      onChange={(e) => setWhere(e.target.value)}
                      placeholder="Anywhere"
                    />
                  </span>
                </label>
                <button type="button" onClick={() => open("Travel dates")}>
                  <CalendarDays />
                  <span>
                    <small>Dates</small>
                    {date(t.start)} – {date(shift(t.start, t.days - 1))}
                  </span>
                </button>
                <button type="button" onClick={() => open("Travelers")}>
                  <Users />
                  <span>
                    <small>Travelers</small>
                    {t.people} traveler{t.people > 1 ? "s" : ""}
                  </span>
                </button>
                <button className="primary">
                  <Search /> Explore
                </button>
              </form>
            </>
          )}
          {page === "My trips" ? (
            <>
              <h2 className="mt-10">My trips</h2>
              <p className="mb-6">
                Trips saved in this browser profile. Live prices may change.
              </p>
              {tripError && (
                <p role="alert">
                  {tripError}{" "}
                  <button className="pill" onClick={refreshTrips}>
                    Retry
                  </button>
                </p>
              )}
              {!trips.length && !tripError && (
                <button className="primary" onClick={() => nav("Discover")}>
                  Discover destinations
                </button>
              )}
              {trips.map((x, i) => {
                const p = places.find((v) => v.name === x.place);
                return (
                  <div className="panel flex items-center gap-4 mb-4" key={i}>
                    <img className="thumb" src={photo(p)} alt="" />
                    <button
                      className="grow text-left"
                      onClick={() => start(p, x)}
                    >
                      <b>{x.place}</b>
                      {x.snapshot?.tripId && (
                        <small className="block break-all">
                          {x.snapshot.tripId}
                        </small>
                      )}
                      {x.snapshot && (
                        <small>
                          {x.snapshot.mode === "live"
                            ? "Approved itinerary"
                            : "Practice itinerary"}{" "}
                          · {x.airport}
                        </small>
                      )}
                      <p>
                        {x.start} · {x.days} days · {x.origin}
                      </p>
                    </button>
                    <button
                      aria-label="Delete saved plan"
                      onClick={() => removeTrip(x)}
                    >
                      <Trash2 />
                    </button>
                  </div>
                );
              })}
            </>
          ) : (
            <section id="collection">
              <div className="section-title">
                <h2>
                  {page === "Saved"
                    ? "Saved destinations"
                    : "Explore destinations"}
                </h2>
                <button
                  className="pill filters"
                  onClick={() => open("Filters")}
                >
                  <SlidersHorizontal /> Filters{month || cap ? " •" : ""}
                </button>
              </div>
              <div className="regions">
                {[
                  "All",
                  "Europe",
                  "Asia",
                  "North America",
                  "South America",
                  "Africa",
                  "Oceania",
                ].map((x) => (
                  <button
                    key={x}
                    className={"pill " + (tab === x ? "on" : "")}
                    onClick={() => filter(x)}
                  >
                    {x}
                  </button>
                ))}
              </div>
              <div className="grid cards">
                {list.map((p) => (
                  <article key={p.id}>
                    <button className="card" onClick={() => start(p)}>
                      <div className="pic">
                        <img alt={p.name} src={photo(p)} />
                        <span>
                          <Clock3 />
                          {p.days} days
                        </span>
                      </div>
                      <h3>
                        {title(p)}
                        <ArrowRight />
                      </h3>
                      <p>
                        <MapPin />
                        {p.city.split(",")[0]}, {p.country}
                      </p>
                      <footer>
                        From <b>${p.daily}</b> / day
                      </footer>
                    </button>
                    <button
                      aria-label={"Save " + p.name}
                      aria-pressed={saved.includes(p.id)}
                      className="heart circle"
                      onClick={() => toggle(p.id)}
                    >
                      <Heart
                        fill={saved.includes(p.id) ? "currentColor" : "none"}
                      />
                    </button>
                  </article>
                ))}
              </div>
              {!list.length && (
                <div className="empty">
                  <p>
                    {page === "Saved" && !saved.length
                      ? "Tap a heart to save a destination."
                      : "No destinations match these filters."}
                  </p>
                  <button className="primary" onClick={() => nav("Discover")}>
                    Explore all destinations
                  </button>
                </div>
              )}
              {!!list.length && (
                <p className="foot">
                  Daily guide estimates in USD per traveler. Flights and rental
                  cars excluded.
                </p>
              )}
            </section>
          )}
        </main>
      )}
      {modal && (
        <Modal name={modal} close={close}>
          {modal === "Departure airport" ? (
            <Airport
              onPick={(origin) => {
                update({ origin });
                close();
              }}
            />
          ) : (
            <>
              {" "}
              {modal === "Filters" ? (
                <>
                  <Field label="Best month to visit">
                    <select
                      value={month}
                      onChange={(e) => setMonth(e.target.value)}
                    >
                      <option value="">Any month</option>
                      {Array.from({ length: 12 }, (_, i) => (
                        <option key={i}>
                          {new Date(2026, i, 1).toLocaleString("en-US", {
                            month: "long",
                          })}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field label="Maximum daily budget per person · USD">
                    <input
                      type="number"
                      min="1"
                      placeholder="Any budget"
                      value={cap}
                      onChange={(e) => limit(e.target.value)}
                    />
                  </Field>
                  <button onClick={clear}>Clear filters</button>
                </>
              ) : modal === "Travelers" ? (
                <Party {...{ t, update, data }} />
              ) : (
                <Dates {...{ t, update }} />
              )}
              <button className="primary" onClick={close}>
                Done
              </button>
            </>
          )}
        </Modal>
      )}
      {guide && (
        <Guide
          t={t}
          p={page === "Plan" ? current : list[0] || hero}
          places={places}
          close={() => chat(false)}
        />
      )}
    </>
  );
}
