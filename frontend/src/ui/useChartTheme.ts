import { useContext, useEffect, useState } from 'react';
import { AuthContext } from '../contexts/AuthContext';

function readTokens() {
  const style = getComputedStyle(document.documentElement);
  const token = (name: string) => style.getPropertyValue(`--ui-${name}`).trim();
  return {
    colors: [1, 2, 3, 4].map(index => token(`chart-${index}`)),
    textColor: token('text'),
    mutedColor: token('muted'),
    gridColor: token('border'),
    backgroundColor: token('surface'),
    fontFamily: token('font'),
  };
}

/** Canvas charts need resolved color values; CSS/SVG charts can consume the same variables directly. */
export function useChartTheme() {
  const { theme } = useContext(AuthContext);
  const [tokens, setTokens] = useState(readTokens);
  useEffect(() => {
    setTokens(readTokens());
  }, [theme]);
  return tokens;
}
