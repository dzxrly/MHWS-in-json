const normalize = (text: string) => text.normalize("NFKC").toLocaleLowerCase();

function matches(text: string, word: string) {
  let start = 0;
  for (const char of word) {
    const index = text.indexOf(char, start);
    if (index < 0) return false;
    start = index + char.length;
  }
  return true;
}

export function searchMatcher(query: string): (text: string) => boolean {
  const words = normalize(query).trim().split(/\s+/);
  return (text) => {
    const normalized = normalize(text);
    return words.every(word => matches(normalized, word));
  };
}
