/** A label and its value in words; a fact without a value is not shown. */
export type TextFact = [label: string, value: string | null | undefined];

export const knownFacts = (facts: TextFact[]) =>
  facts.filter(([, value]) => value);
