"use client";
import { scrollToTop } from "./ui";
import { useState } from "react";
import { api, Modal, date, shift } from "./ui";
import FinalTrip from "./final-trip";
export default function Agent({
  t: inputs,
  p,
  report: r,
  previous,
  update,
  show,
  alternate,
  finish,
  busy,
  wait,
  error,
  fail,
  retry,
  back,
  nav,
}) {
  const removed = Object.keys(r.removed || {});
  const t = { ...inputs };
  if (removed.includes("Flights"))
    Object.assign(t, {
      flight: false,
      one_way: false,
      airlines: [],
      departure: "flexible",
    });
  if (removed.includes("Hotels"))
    Object.assign(t, { hotel: false, min_rating: 0 });
  if (removed.includes("Car rental"))
    Object.assign(t, {
      car: false,
      pickup: null,
      dropoff: null,
      pickup_time: "10:00",
      dropoff_time: "10:00",
    });
  const [service, select] = useState("");
  const money = (n) =>
    new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: t.currency,
      currencyDisplay: "code",
    }).format(n);
  const [dismissed, dismiss] = useState(null);
  const suggestion = r.suggestion;
  const offer = suggestion && r.options[suggestion.service][suggestion.index];
  const options = r.options[service];
  async function act(kind, index, target = service) {
    if (busy) return;
    wait(true);
    fail("");
    try {
      if (["revise", "remove", "restore"].includes(kind)) {
        const revised = await api("revise", {
          draft: r.draft,
          action: kind === "revise" ? "select" : kind,
          service: target,
          index,
        });
        if (target === "Dates") {
          const dates = { start: revised.start };
          if (revised.rental) {
            const [from, to] = revised.rental.split(" to ");
            [dates.pickup, dates.pickup_time] = from.split(" ");
            [dates.dropoff, dates.dropoff_time] = to.split(" ");
          }
          update(dates);
          scrollToTop();
        }
        show(revised);
        select("");
        return;
      }
      const result = await api("decision", {
        ticket: r.draft,
        approve: kind === "approve",
      });
      if (kind === "edit") {
        back();
        return;
      }
      if (result.status !== "approved")
        throw Error("Approval did not complete.");
      const { ticket, draft, options, suggestion, date_tip, ...snapshot } = r;
      const next = {
        ...t,
        airport: r.airport,
        choices: {},
        one_way: t.flight && t.one_way,
      };
      if (r.rental) {
        const [from, to] = r.rental.split(" to ");
        [next.pickup, next.pickup_time] = from.split(" ");
        [next.dropoff, next.dropoff_time] = to.split(" ");
      }
      finish(next, {
        ...snapshot,
        original: t.airport,
        created: result.created,
        tripId: result.tripId,
        version: result.version,
        saveToken: result.saveToken,
        bookingIds: result.bookingIds,
        links: result.links,
        simulation: result.simulation,
      });
    } catch (e) {
      fail(e.message);
      if (kind === "edit") back();
    } finally {
      wait(false);
    }
  }
  async function add(service, preferences) {
    if (busy) return;
    wait(true);
    fail("");
    try {
      const revised = await api("trips/add-draft", {
        draft: r.draft,
        service,
        ...preferences,
      });
      const field = { Flights: "flight", Hotels: "hotel", "Car rental": "car" }[
        service
      ];
      update({
        ...preferences,
        [field]: true,
        flex_days: 0,
        ...(service === "Flights" ? { airlines: [] } : {}),
      });
      show(revised);
    } finally {
      wait(false);
    }
  }
  const edit = () => act("edit");
  const canRetry =
    t.flight &&
    !r.offers.Flights &&
    alternate &&
    r.airport === t.airport &&
    !r.events.some((e) => e.tool === "nearby");
  const [kept, keepDates] = useState(null);
  const alt = r.date_tip;
  const range = (start) =>
    date(start) +
    " – " +
    date(shift(start, t.days - 1)) +
    ", " +
    shift(start, t.days - 1).slice(0, 4);
  const dateCard = alt && kept !== r.draft && (
    <section className="advisor" aria-label="Flexible dates recommendation">
      <small>
        Flexible dates ·{" "}
        {r.mode === "live" ? "Estimated savings" : "Simulated savings"}
      </small>
      <h3>Save {money(alt.savings)} by moving your trip</h3>
      <p>
        {range(r.start)} · {money(r.total)}
      </p>
      <strong>
        {range(alt.start)} · {money(alt.total)}
      </strong>
      <p>
        Same {t.days} days and{" "}
        {t.people === 1 ? "one traveler" : t.people + " travelers"}. Your
        preferences still fit.
      </p>
      <details>
        <summary>Compare trip details</summary>
        {Object.entries(alt.offers).map(([k, v]) => (
          <div key={k} className="mt-3">
            <b>
              {k} · {money(r.offers[k].amount)} → {money(v.amount)}
            </b>
            <p>
              {v.name} · {v.detail}
            </p>
            {v.return_detail && (
              <p>
                {v.return_name} · {v.return_detail}
              </p>
            )}
          </div>
        ))}
      </details>
      <div className="flex flex-wrap gap-2">
        <button
          className="pill on"
          disabled={busy}
          onClick={() => act("revise", null, "Dates")}
        >
          Use recommended dates
        </button>
        <button
          className="pill"
          disabled={busy}
          onClick={() => keepDates(r.draft)}
        >
          Keep original dates
        </button>
      </div>
    </section>
  );
  const tip = offer && dismissed !== r.draft && (
    <section className="advisor" aria-label="Travel recommendation">
      <small>Travel recommendation</small>
      <h3>
        {+suggestion.savings > 0
          ? "Save " + money(suggestion.savings) + " for your group"
          : suggestion.reason}
      </h3>
      <p>
        {suggestion.period && "Departure · " + suggestion.period + " · "}
        {offer.name}
      </p>
      <p>{offer.detail}</p>
      {offer.return_detail && (
        <p>
          Return · {offer.return_name} · {offer.return_detail}
        </p>
      )}
      {+suggestion.savings > 0 && <p>{suggestion.reason}</p>}
      {+suggestion.savings < 0 && (
        <p>Costs {money(-suggestion.savings)} more for your group.</p>
      )}
      <strong>New group estimate · {money(suggestion.total)}</strong>
      <div className="flex flex-wrap gap-2">
        <button
          className="pill on"
          disabled={busy}
          onClick={() => act("revise", suggestion.index, suggestion.service)}
        >
          Accept recommendation
        </button>
        <button
          className="pill"
          disabled={busy}
          onClick={() => dismiss(r.draft)}
        >
          Keep my choice
        </button>
      </div>
    </section>
  );
  const controls = (
    <>
      {!r.tripId &&
        r.issues.map((x) => (
          <div className="warn" key={x}>
            {x}
          </div>
        ))}
      {canRetry && (
        <>
          <button className="pill" disabled={busy} onClick={retry}>
            Try {alternate.name}
          </button>
          <small>
            {alternate.km} km from the destination.{" "}
            {t.mode === "live"
              ? "Rechecks prices with up to six provider requests."
              : "Simulated prices."}
          </small>
        </>
      )}
      {error && (
        <div role="alert" className="warn">
          {error}
        </div>
      )}
      {r.ticket && (
        <>
          {!r.tripId && (
            <small>
              {r.offers.Flights && r.mode !== "live"
                ? "Approval simulates a flight booking for this itinerary. "
                : "Approve this version of your itinerary. "}
              Payments are not yet available. Nothing will be booked or charged.
            </small>
          )}
          <button
            className="primary"
            disabled={busy}
            onClick={() => act("approve")}
          >
            {r.tripId
              ? "Approve changes"
              : Object.keys(r.offers).length
                ? "Finalize itinerary and proceed to payment"
                : "Finalize itinerary"}
          </button>
        </>
      )}
      {!r.tripId && (
        <button className="pill" disabled={busy} onClick={edit}>
          Decline and edit
        </button>
      )}
    </>
  );
  return (
    <>
      <FinalTrip
        t={t}
        p={p}
        r={{ ...r, original: t.airport }}
        edit={edit}
        nav={nav}
        review={{
          controls,
          previous,
          busy,
          select,
          add,
          remove: (key) => act("remove", null, key),
          restore: (key) => act("restore", null, key),
          tip: (
            <>
              {dateCard}
              {tip}
            </>
          ),
          dateInfo: r.coverage && (
            <details>
              <summary>{r.coverage}</summary>
              {r.checked_dates.length > 0 && (
                <p>
                  Other start dates · {r.checked_dates.map(date).join(", ")}
                </p>
              )}
            </details>
          ),
        }}
      />
      {options && (
        <Modal
          side
          name={"Change " + service.toLowerCase()}
          close={() => {
            if (!busy) {
              select("");
              fail("");
            }
          }}
        >
          <p>
            Choosing an offer locks it. We’ll recheck prices and timing for the
            remaining items.
          </p>
          {service in r.locks && (
            <button
              className="pill"
              disabled={busy}
              onClick={() => act("revise", null)}
            >
              Unlock and optimize
            </button>
          )}
          {error && (
            <div role="alert" className="warn">
              {error}
            </div>
          )}
          {options.map((o, i) => (
            <section key={i} className="panel quote">
              <b>{o.name}</b>
              <p>{o.detail}</p>
              {o.return_name && (
                <>
                  <b>Return · {o.return_name}</b>
                  <p>{o.return_detail}</p>
                </>
              )}
              <b>{money(o.amount)}</b>
              <button
                className="primary"
                disabled={busy || r.locks[service] === i}
                onClick={() => act("revise", i)}
              >
                {r.locks[service] === i ? "Locked" : "Select and lock"}
              </button>
            </section>
          ))}
        </Modal>
      )}
    </>
  );
}
