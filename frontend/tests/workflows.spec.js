import { test, expect } from "@playwright/test";
import { randomBytes } from "node:crypto";
const pass = process.env.CAMPUS_SEED_PASSWORD;
const passwords = { admin: pass };
test.beforeAll(async ({ request }) => {
  if (!pass || process.env.CAMPUS_E2E_DISPOSABLE !== "yes")
    throw new Error(
      "Use a disposable seeded database and set CAMPUS_SEED_PASSWORD and CAMPUS_E2E_DISPOSABLE=yes.",
    );
  const login = await request.post("/api/auth/login", {
    data: { email: "admin@campus.example", password: pass, portal: "admin" },
  });
  expect(login.ok()).toBeTruthy();
  const headers = {
    Authorization: "Bearer " + (await login.json()).access_token,
  };
  const people = await (await request.get("/api/users", { headers })).json();
  for (const name of ["staff", "staff2"]) {
    const email = name + "@campus.example",
      user = people.find((p) => p.email === email);
    passwords[name] = randomBytes(24).toString("hex");
    const issued = await request.put("/api/users/" + user.id + "/password", {
      headers,
      data: { password: passwords[name] },
    });
    expect(issued.ok()).toBeTruthy();
  }
});
async function login(page, role) {
  await page.goto("/login?portal=" + (role === "admin" ? "Admin" : "Staff"));
  await page.getByLabel("Email address").fill(role + "@campus.example");
  await page.getByLabel("Password", { exact: true }).fill(passwords[role]);
  await page.getByRole("button", { name: "Login" }).click();
  await expect(page.getByRole("heading", { name: /Welcome,/ })).toBeVisible();
}
test("registration, complaint, review, assignment, repair and feedback", async ({
  page,
  browser,
  baseURL,
}) => {
  const key = Date.now();
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Browser Student");
  await page.getByLabel("Email address").fill("browser" + key + "@example.org");
  await page.getByLabel("Password", { exact: true }).fill(pass);
  await page.getByRole("button", { name: "Create student account" }).click();
  await expect(page).toHaveURL(/dashboard$/);
  await page.goto("/submit");
  for (const [label, value] of [
    ["Complaint title", "Browser repair " + key],
    ["Building", "North Hall"],
    ["Floor", "2"],
    ["Room number", "202"],
    ["Description", "Electrical socket emits sparks."],
  ])
    await page.getByLabel(label, { exact: true }).fill(value);
  await page.getByRole("button", { name: "Submit complaint" }).click();
  await expect(page.getByText("Rule-based fallback")).toBeVisible();
  const path = new URL(page.url()).pathname;
  await page
    .getByRole("button", { name: "Request correction", exact: true })
    .click();
  await page.getByLabel("Field to correct").selectOption("building");
  await page.getByLabel("Proposed new value").fill("East Hall");
  await page
    .getByLabel("Reason", { exact: true })
    .fill("Confirmed the building");
  await page.getByRole("button", { name: "Send correction request" }).click();
  await expect(page.getByText("Building · Pending")).toBeVisible();
  const admin = await browser.newPage({ baseURL });
  await login(admin, "admin");
  await admin.goto(path);
  await admin
    .getByRole("button", { name: "Approve correction", exact: true })
    .click();
  await expect(admin.getByText("Building · Approved")).toBeVisible();
  await admin.getByRole("button", { name: "Move to Under Review" }).click();
  await admin
    .getByLabel("Assign maintenance staff")
    .selectOption({ label: "Robin Patel · Facilities" });
  await admin.getByRole("button", { name: "Assign complaint" }).click();
  await expect(admin.locator(".pagehead .badge")).toHaveText("Assigned");
  const staff = await browser.newPage({ baseURL });
  await login(staff, "staff");
  await staff.goto(path);
  await page.reload();
  await page
    .getByRole("button", { name: "Submit approved correction" })
    .click();
  await expect(page.getByText("Building · Applied")).toBeVisible();
  await staff.reload();
  await staff
    .getByRole("button", { name: "Acknowledge corrected details" })
    .click();
  const start = new Date(
      Date.now() + 86400000 * (5 + Number(path.split("/").pop())),
    ),
    end = new Date(start.getTime() + 3600000);
  await staff
    .getByLabel("Appointment start (UTC)")
    .fill(start.toISOString().slice(0, 16));
  await staff
    .getByLabel("Appointment end (UTC)")
    .fill(end.toISOString().slice(0, 16));
  await staff.getByRole("button", { name: "Propose appointment" }).click();
  await expect(staff.locator(".pagehead .badge")).toHaveText(
    "Appointment Proposed",
  );
  await page.reload();
  await page.getByRole("button", { name: "Accept appointment" }).click();
  await expect(page.locator(".pagehead .badge")).toHaveText("Scheduled");
  await staff.reload();
  await staff.getByRole("button", { name: "Start task" }).click();
  await expect(staff.locator(".pagehead .badge")).toHaveText("In Progress");
  await staff
    .getByLabel("Progress notes")
    .fill("Checked the reported location.");
  await staff.getByRole("button", { name: "Add progress note" }).click();
  await expect(staff.locator(".timeline")).toContainText(
    "Checked the reported location.",
  );
  await staff
    .getByLabel("Resolution notes")
    .fill("Socket replaced and tested.");
  await staff
    .getByLabel("Completion photos")
    .setInputFiles("public/campus.jpg");
  await staff.getByRole("button", { name: "Submit work completed" }).click();
  await expect(staff.locator(".pagehead .badge")).toHaveText(
    "Awaiting Student Confirmation",
  );
  await page.reload();
  await expect(page.getByAltText("Staff completion evidence")).toBeVisible();
  await page.getByRole("button", { name: "Confirm resolved" }).click();
  await expect(page.locator(".pagehead .badge")).toHaveText(
    "Awaiting Admin Closure",
  );
  await admin.reload();
  await admin
    .getByLabel("Closure notes")
    .fill("Verified student confirmation.");
  await admin.getByRole("button", { name: "Approve final closure" }).click();
  await expect(admin.locator(".pagehead .badge")).toHaveText("Closed");
  await page.reload();
  await page.getByLabel("Feedback", { exact: true }).fill("Repair confirmed.");
  await page.getByRole("button", { name: "Submit feedback" }).click();
  await expect(page.getByText("Student rating · 5/5")).toBeVisible();

  await expect(page.locator(".pagehead .badge")).toHaveText("Closed");
  await admin.close();
  await staff.close();
});
test("admin uploads a guide and receives a cited answer", async ({ page }) => {
  await login(page, "admin");
  await page.goto("/knowledge");
  const name = "Transit guide " + Date.now() + ".txt";
  await page.getByLabel("Campus guides and policies").setInputFiles({
    name,
    mimeType: "text/plain",
    buffer: Buffer.from(
      "The bicycle shelter uses a turquoise access token. Ask the transport desk for the bicycle shelter token.",
    ),
  });
  await page.getByRole("button", { name: "Upload and index" }).click();
  await expect(page.getByRole("heading", { name })).toBeVisible();
  await page.goto("/assistant");
  await page
    .getByLabel("Your question")
    .fill("Which access token does the bicycle shelter use?");
  await page.getByRole("button", { name: "Send question" }).click();
  await expect(page.getByText("[1] " + name + " · p. 1")).toBeVisible();
  await page.goto("/knowledge");
  await page
    .getByRole("button", { name: "Delete " + name, exact: true })
    .click();
  await page
    .getByRole("button", { name: "Delete document", exact: true })
    .click();
  await expect(page.getByRole("heading", { name, exact: true })).toHaveCount(0);
});
test("public and administrative screens render on desktop and mobile", async ({
  page,
}) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "CampusWorks" }),
  ).toBeVisible();
  if (process.env.CAPTURE_DOCS)
    await page.screenshot({ path: "../docs/landing.png", fullPage: true });
  await login(page, "admin");
  await page.goto("/analytics");
  await expect(
    page.getByRole("heading", { name: "Complaints by category" }),
  ).toBeVisible();
  if (process.env.CAPTURE_DOCS)
    await page.screenshot({ path: "../docs/analytics.png", fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/dashboard");
  await page.getByRole("button", { name: "Toggle navigation" }).click();
  await page.getByRole("link", { name: "People", exact: true }).click();
  await expect(page.getByRole("heading", { name: "People" })).toBeVisible();
});

test("both individual staff identities reach their own workspace", async ({
  page,
}) => {
  for (const [role, name] of [
    ["staff", "Robin"],
    ["staff2", "Jordan"],
  ]) {
    await page.goto("/");
    await page.getByRole("link", { name: "Staff Portal" }).click();
    await expect(
      page.getByRole("form", { name: "Staff Portal" }),
    ).toBeVisible();
    await login(page, role);
    await expect(page).toHaveURL(/staff\/dashboard$/);
    await expect(
      page.getByRole("heading", { name: "Welcome, " + name }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Scheduled tasks" }),
    ).toBeVisible();
    await page.goto("/people");
    await expect(page).toHaveURL(/staff\/dashboard$/);
    await page.getByRole("button", { name: "Sign out" }).click();
  }
});

test("portal registration controls and generic errors", async ({ page }) => {
  for (const portal of ["Staff", "Admin", "Student"]) {
    await page.goto("/login?portal=" + portal);
    await expect(
      page.getByRole("heading", { name: portal + " Portal" }),
    ).toBeVisible();
    await expect(
      page.getByText("MAINTENANCE WORKSPACE", { exact: true }),
    ).toBeVisible();
    await expect(page.locator(".authphoto")).toBeVisible();
    const create = page.getByRole("link", { name: /create an account/i });
    await expect(create).toHaveCount(portal === "Student" ? 1 : 0);
    await page
      .getByLabel("Email address")
      .fill(
        portal === "Admin" ? "staff@campus.example" : "admin@campus.example",
      );
    await page
      .getByLabel("Password", { exact: true })
      .fill(portal === "Admin" ? passwords.staff : passwords.admin);
    await page.getByRole("button", { name: "Login", exact: true }).click();
    await expect(
      page.getByText("Invalid email or password.", { exact: true }),
    ).toBeVisible();
  }
});
