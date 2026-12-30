export interface PasswordRuleResult {
  id: string;
  label: string;
  met: boolean;
}

export const PATIENT_PASSWORD_MIN_LENGTH = 12;

export function evaluatePasswordPolicy(password: string): PasswordRuleResult[] {
  return [
    {
      id: "length",
      label: `At least ${PATIENT_PASSWORD_MIN_LENGTH} characters`,
      met: password.length >= PATIENT_PASSWORD_MIN_LENGTH,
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
      label: "One special character (!@#$%^&*)",
      met: /[^A-Za-z0-9]/.test(password),
    },
  ];
}

export function isPasswordPolicySatisfied(password: string): boolean {
  return evaluatePasswordPolicy(password).every((rule) => rule.met);
}
