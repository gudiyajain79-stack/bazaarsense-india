const PID_KEY = 'bazaarsense_profile_id';
const PNAME_KEY = 'bazaarsense_profile_name';

export function getDeviceProfileId(): string {
  try {
    let pid = localStorage.getItem(PID_KEY);
    if (!pid || pid.length < 4) {
      const rand = Math.random().toString(36).slice(2, 8);
      const ts = Date.now().toString(36).slice(-4);
      pid = `dev_${ts}${rand}`;
      localStorage.setItem(PID_KEY, pid);
    }
    return pid;
  } catch {
    return 'default';
  }
}

export function setDeviceProfileId(nextId: string): string {
  const cleaned = nextId.replace(/[^a-zA-Z0-9_-]/g, '').slice(0, 48) || getDeviceProfileId();
  try {
    localStorage.setItem(PID_KEY, cleaned);
  } catch {
    // ignore storage errors
  }
  return cleaned;
}

export function getDeviceProfileName(): string {
  try {
    return localStorage.getItem(PNAME_KEY) || 'This Device';
  } catch {
    return 'This Device';
  }
}

export function setDeviceProfileName(name: string): void {
  try {
    localStorage.setItem(PNAME_KEY, (name || '').trim().slice(0, 28) || 'This Device');
  } catch {
    // ignore
  }
}
