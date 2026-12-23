export interface PasswordRule {
  id: string;
  label: string;
  met: boolean;
}

export function evaluatePasswordRules(password: string, minLength = 12): PasswordRule[] {
  return [
    {
      id: "length",
      label: `At least ${minLength} characters`,
      met: password.length >= minLength,
    },
    {
      id: "upper",
      label: "One uppercase letter (A-Z)",
      met: /[A-Z]/.test(password),
    },
    {
      id: "lower",
      label: "One lowercase letter (a-z)",
      met: /[a-z]/.test(password),
    },
    {
      id: "digit",
      label: "One number (0-9)",
      met: /[0-9]/.test(password),
    },
    {
      id: "special",
      label: "One special character (!@#$%^&*...)",
      met: /[^A-Za-z0-9]/.test(password),
    },
  ];
}

export function isPasswordPolicySatisfied(password: string, minLength = 12): boolean {
  return evaluatePasswordRules(password, minLength).every((rule) => rule.met);
}
