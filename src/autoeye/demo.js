// The demo venue: where "you" are. Oxford St, Paddington in Sydney, because the
// public cameras there (Live Traffic NSW) show cars parked at the kerb.
// Keep in step with VENUE in autoeye/parking/service.py.
export const VENUE = {
  name: 'Oxford St, Paddington',
  city: 'Sydney',
  lat: -33.886,
  lon: 151.223,
  tz: 'Australia/Sydney',
};

export const venueTime = () =>
  new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit', timeZone: VENUE.tz });
