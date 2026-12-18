import { Suspense } from "react";

import { NewProduct } from "@/components/menu/product-editor";

export default function NewProductPage() {
  return (
    <Suspense>
      <NewProduct />
    </Suspense>
  );
}
