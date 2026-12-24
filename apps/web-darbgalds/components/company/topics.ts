import type { Profile } from "@shared/lib/types";
import { companyTopics } from "@shared/lib/company-topics";
import { factCount } from "@shared/lib/register-facts";

const groups: [title: string, keys: string[]][] = [
  ["Uzņēmums", ["people", "graph", "address", "chronology", "registry"]],
  ["Finanses un darbs", ["reports", "tax", "competitors", "vacancies"]],
  [
    "Publiskā nauda",
    ["contracts", "construction", "funding", "state-aid", "rural"],
  ],
  [
    "Atļaujas un pārbaudes",
    ["records", "sanctions", "licences", "trademarks", "environment"],
  ],
];

export type Topic = { key: string; label: string; count: number | null };
export type TopicGroup = { title: string; topics: Topic[] };

/** How many records a topic holds, where the profile already says so. */
function recordCount(data: Profile, key: string): number | null {
  const counts: Record<string, number | null | undefined> = {
    people: data.people.withheld ? null : data.people.groups.length,
    reports: data.financials.length,
    funding: data.funding_count,
    records: factCount(data.register_facts),
    vacancies: data.vacancy_count,
    licences: data.licence_count,
    trademarks: data.ip_rights_count,
    rural: data.rural_support_count,
    environment: data.environment_count,
    "state-aid": data.state_aid_count,
  };
  return counts[key] || null;
}

/** The company's detail topics; one unknown to the groups joins the last group. */
export function topicGroups(data: Profile): TopicGroup[] {
  const grouped = new Set(groups.flatMap(([, keys]) => keys));
  const topics = companyTopics(data).map(([key, label]) => ({
    key,
    label,
    count: recordCount(data, key),
  }));
  return groups
    .map(([title, keys], index) => ({
      title,
      topics: topics.filter(
        ({ key }) =>
          keys.includes(key) ||
          (index === groups.length - 1 && !grouped.has(key)),
      ),
    }))
    .filter((group) => group.topics.length);
}
