export type Tab = 'home' | 'check' | 'top' | 'plans' | 'history' | 'feed' | 'autopilot' | 'access';

const TABS: Tab[] = ['home', 'check', 'top', 'plans', 'history', 'feed', 'autopilot', 'access'];

export function readTab(): Tab {
  const hash = window.location.hash.replace('#', '');
  return TABS.includes(hash as Tab) ? (hash as Tab) : 'home';
}

export function hashFor(tab: Tab): string {
  return tab === 'home' ? '' : `#${tab}`;
}