const { chromium } = require("./.tools/runtime/node_modules/playwright-core");
const assert = require("node:assert/strict");
(async () => {
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  try {
    for (const width of [1360, 390]) {
      const p = await browser.newPage({ viewport: { width, height: 900 } });
      p.setDefaultTimeout(26000);
      p.on("pageerror", (e) => console.log(e.message));
      await p.goto("http://127.0.0.1:3200");
      await p.locator(".card").filter({ hasText: "Taj Mahal" }).click();
      const click = (name) =>
        p.getByRole("button", { name, exact: true }).click();
      const shot = (key) =>
        p.screenshot({
          path: "/tmp/trip" + key + width + ".png",
          fullPage: true,
        });
      await p.getByLabel("Rental car", { exact: true }).check();
      await p.getByLabel("Pickup time").fill("17:00");
      await p.locator(".airlinePicker summary").click();
      for (const airline of ["Delta Air Lines", "American Airlines"])
        await p.getByLabel(airline, { exact: true }).check();
      await p.locator(".airlinePicker summary").click();
      await p.getByLabel("Preferred departure").selectOption("morning");
      await p.getByLabel("Hotel guest rating").selectOption("4");
      await p.getByLabel("Search mode").selectOption("recovery");
      if (width === 1360) await p.getByLabel(/Try New Delhi/).check();
      await p.getByLabel("Total group budget").fill("1100");
      await p.getByLabel("Meals, activities and transfers").fill("50");
      await shot("form");
      await click("Plan with AI");
      if (width === 390) await click("Try New Delhi (DEL)");
      await p.getByText(/Proposed arrival at DEL/).waitFor();
      await p.getByText(/Save USD.*110/).waitFor();
      assert.equal(
        await p.getByText("Change flight", { exact: true }).count(),
        0,
      );
      await p.getByText(/Outside your preferred airlines/).waitFor();
      assert.equal(await p.getByText(/DEMO-/).count(), 0);
      await shot("plan");
      if (width === 1360) {
        await click("Accept recommendation");
        await p.locator(".service").filter({ hasText: "13:00" }).waitFor();
      } else {
        await click("Keep my choice");
        await p.locator(".service").filter({ hasText: "07:30" }).waitFor();
      }
      await click("Change selections");
      for (const kind of ["flight", "hotel", "car rental"]) {
        await click("Change " + kind);
        const scope =
          kind === "flight"
            ? p.locator("dialog section").filter({ hasText: "07:30" })
            : p.locator("dialog");
        await scope.getByText("Select and lock").last().click();
        await p.locator("dialog").waitFor({ state: "hidden" });
      }
      assert.equal(await p.getByText(/· Locked/).count(), 3);
      assert.equal(
        await p.getByText("Finalize itinerary and proceed to payment").count(),
        0,
      );
      for (const kind of ["flight", "hotel", "car rental"]) {
        await click("Change " + kind);
        await click("Unlock and optimize");
        await p.locator("dialog").waitFor({ state: "hidden" });
      }
      await click("Finalize itinerary and proceed to payment");
      await p.getByText("Payments aren’t enabled yet.").waitFor();
      const ref = await p.getByText(/^DEMO-[A-F0-9]{10}$/).innerText();
      await p.getByText(/Outbound · Delta Air Lines/).waitFor();
      await p.getByText(/No bookings have been made/).waitFor();
      assert.equal(await p.locator("main input").count(), 0);
      assert.ok(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth + 1,
        ),
      );
      const download = p.waitForEvent("download");
      await p.getByText("Download itinerary").click();
      const file = require("node:fs").readFileSync(
        await (await download).path(),
        "utf8",
      );
      assert.match(file, /PHX → DEL/);
      assert.ok(file.includes("Simulated flight booking · " + ref));
      await click("Save to My trips");
      await p
        .getByRole("status")
        .filter({ hasText: "Saved in My trips" })
        .waitFor();
      await click("View My trips");
      const entry = p.getByText("Practice itinerary", { exact: false });
      await entry.waitFor();
      assert.equal(await entry.count(), 1);
      await entry.click();
      await p.getByText(ref, { exact: true }).waitFor();
      await click("View My trips");
      await entry.waitFor();
      assert.equal(await entry.count(), 1);
      await p.reload();
      await p.locator("nav").getByText("My trips").click();
      await p.getByText("Practice itinerary", { exact: false }).click();
      assert.ok(
        await p.getByRole("button", { name: "View My trips" }).isEnabled(),
      );
      await click("Edit trip");
      await p.getByRole("button",{name:/Update trip details/}).click();
      assert.equal(await p.getByLabel("Arrival airport").inputValue(), "DEL");
      for (const label of ["Flight type", "Hotel guest rating"])
        await p.getByLabel(label).selectOption("skip");
      await p.getByLabel("Rental car", { exact: true }).uncheck();
      await p.getByLabel("Meals, activities and transfers").fill("");
      await click("Review changes");
      await p.getByText("Unpriced", { exact: true }).waitFor();
      await p.getByText(/No services are priced/).waitFor();
      await click("Back to trip details");
      await p.getByRole("heading",{name:"Update trip details"}).waitFor();
      await p.getByLabel("Flight type").selectOption("round");
      await p.getByLabel("Hotel guest rating").selectOption("4");
      await p.getByLabel("Rental car", { exact: true }).check();
      await p.getByLabel("Pickup time").fill("17:00");
      const start = await p.getByLabel("Trip start").inputValue();
      const later = new Date(Date.parse(start) + 2 * 86400000)
        .toISOString()
        .slice(0, 10);
      assert.equal(await p.getByLabel("Date flexibility").inputValue(), "0");
      await p.getByLabel("Date flexibility").selectOption("3");
      await click("Review changes");
      await p
        .locator("summary")
        .filter({ hasText: /Compared 6 of 6/ })
        .waitFor();
      const dates = p.getByRole("region", {
        name: "Flexible dates recommendation",
      });
      await dates.getByText(/Save USD.*140/).waitFor();
      await dates.getByText("Compare trip details").click();
      assert.ok(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth + 1,
        ),
      );
      await click(
        width === 1360 ? "Use recommended dates" : "Keep original dates",
      );
      await dates.waitFor({ state: "hidden" });
      await click("Approve changes");
      await click("View itinerary");
      await p.getByText("Your itinerary", { exact: true }).waitFor();
      await click("Edit trip");
      await p.getByRole("button",{name:/Update trip details/}).click();
      assert.equal(
        await p.getByLabel("Trip start").inputValue(),
        width === 1360 ? later : start,
      );
      assert.equal(
        await p.getByLabel("Pickup date").inputValue(),
        width === 1360 ? later : start,
      );
      console.log(width, "passed");
      await p.close();
    }
  } finally {
    await browser.close();
  }
})();
