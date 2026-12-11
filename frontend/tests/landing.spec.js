import { test, expect } from "@playwright/test";

for (const viewport of [
  { width: 1440, height: 900 },
  { width: 390, height: 844 },
]) {
  test(`homepage shows only role portals at ${viewport.width}px`, async ({
    page,
  }) => {
    await page.setViewportSize(viewport);
    await page.goto("/");
    await expect(
      page.getByRole("heading", { name: "CampusWorks" }),
    ).toBeVisible();
    await expect(page.locator("header nav")).toHaveText("How It Works");
    await expect(page.getByRole("link")).toHaveCount(4);
    await expect(page.locator("main a svg")).toHaveCount(3);
    await expect(page.locator("body")).not.toContainText(
      /Report an issue|Open workspace|Campus services|Maintenance at a glance|Issue reporting|Complaint tracking|Campus assistant|Sign in|A better campus/i,
    );
    const photo = page.locator("main img");
    await expect(photo).toBeVisible();
    await expect(photo).toHaveAttribute("src", "/campus.jpg");
    await expect
      .poll(() => photo.evaluate((img) => img.naturalWidth))
      .toBeGreaterThan(0);
    for (const role of ["Student", "Staff", "Admin"]) {
      await page
        .getByRole("link", { name: role + " Portal", exact: true })
        .click();
      await expect(page).toHaveURL(new RegExp("/login\\?portal=" + role + "$"));
      await expect(
        page.getByRole("heading", { name: role + " Portal" }),
      ).toBeVisible();
      await page.goBack();
    }
    await page.getByRole("link", { name: "How It Works" }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.getByRole("button", { name: "Close" }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
  });
}
