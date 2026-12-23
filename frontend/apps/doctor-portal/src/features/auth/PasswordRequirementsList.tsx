import { evaluatePasswordRules } from "./passwordPolicy";

export function PasswordRequirementsList({
  password,
  minLength = 12,
}: {
  password: string;
  minLength?: number;
}) {
  const rules = evaluatePasswordRules(password, minLength);

  return (
    <ul
      aria-label="Password requirements"
      className="grid grid-cols-1 gap-1.5 rounded-xl border border-slate-200 bg-slate-50/80 p-3 text-xs sm:grid-cols-2"
    >
      {rules.map((rule) => (
        <li
          key={rule.id}
          className={`flex items-center gap-2 transition-colors ${
            rule.met ? "font-medium text-teal-700" : "text-slate-500"
          }`}
        >
          <span
            aria-hidden="true"
            className={`inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-[10px] ${
              rule.met
                ? "bg-teal-600 text-white"
                : "border border-slate-300 bg-white text-slate-400"
            }`}
          >
            {rule.met ? "✓" : "•"}
          </span>
          <span>{rule.label}</span>
        </li>
      ))}
    </ul>
  );
}
