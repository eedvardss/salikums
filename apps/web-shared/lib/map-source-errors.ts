/**
 * Which notice a failed map source raises: a layer notice for overlay, photo
 * and cadastre tiles, or a map notice when the base map itself failed.
 */
export type SourceErrorNotice = { scope: "map" | "layer"; message: string };

export function sourceErrorNotice(
  sourceId: string | undefined,
  layers: Record<string, { label: string }>,
): SourceErrorNotice | null {
  if (sourceId === "photo-map")
    return {
      scope: "layer",
      message:
        "Foto karti neizdevās pilnībā ielādēt. Pārslēdzies uz ielu karti vai mēģini vēlreiz.",
    };
  if (sourceId && Object.hasOwn(layers, sourceId))
    return {
      scope: "layer",
      message: `${layers[sourceId].label}: slāni neizdevās pilnībā ielādēt.`,
    };
  if (sourceId === "parcels" || sourceId === "buildings")
    return { scope: "layer", message: "VZD slāni neizdevās pilnībā ielādēt." };
  if (!sourceId)
    return {
      scope: "map",
      message:
        "Kartes fonu neizdevās pilnībā ielādēt. Pārbaudi interneta savienojumu.",
    };
  return null;
}
