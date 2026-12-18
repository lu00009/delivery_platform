import { Suspense } from "react";

import { RegisterWizard } from "@/components/register/register-wizard";

export default function RegisterPage() {
  return (
    <Suspense>
      <RegisterWizard />
    </Suspense>
  );
}
