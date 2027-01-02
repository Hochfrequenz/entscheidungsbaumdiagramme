import { describe, expect, it } from "vitest";

import { isLoginReturn } from "./loginReturn";

describe("isLoginReturn", () => {
  it.each([
    "?code=abc&state=xyz",
    "?state=xyz&code=abc",
    "?error=access_denied&state=xyz",
    "?error=access_denied&error_description=denied&state=xyz",
    "?utm_source=mail&code=abc&state=xyz",
  ])("treats %s as a return from the login", (search) => {
    expect(isLoginReturn(search)).toBe(true);
  });

  it.each([
    "",
    "?postcode=1",
    "?utm_code=x",
    "?code=abc",
    "?state=xyz",
    "?error=access_denied",
    "?error_description=denied&state=xyz",
    "?code=abc&error=access_denied",
    "?postcode=1&state=xyz",
    "?code=abc&estate=xyz",
    "?Code=abc&State=xyz",
    "?code=&state=xyz",
    "?code=abc&state=",
    "?error=&state=xyz",
    "?code&state",
    "?next=%3Fcode%3Dabc%26state%3Dxyz",
  ])("treats '%s' as an ordinary URL", (search) => {
    expect(isLoginReturn(search)).toBe(false);
  });
});
