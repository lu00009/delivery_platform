import { EditProduct } from "@/components/menu/product-editor";

export default async function ProductPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <EditProduct productId={id} />;
}
