# AutoEye Notification

The driver's single AutoEye conversation. Paired drivers get Parking Guard alerts (departure, interaction, blocked view, camera outage) and Vehicle Recovery updates (case recap, possible sightings, evidence readiness) in this one chat.

## Try it

- “Preview a departure at 2:34 PM in W3.”
- “Preview a blocked camera at 9:05 AM in E2.”
- “What can you do?”

## What the public sample does

It formats a clearly labeled **demo alert** from synthetic fixture data. The alert has an event time, source camera, confidence limits and the actions a paired driver would get: Replay, This was me, Start recovery. It checks the space against the demo camera layout and refuses spaces that no recordable camera sees.

## Limitations

- The public sample uses synthetic data only. It does not monitor a car, read owner records or send real alerts.
- Private alerts, photos and map links need pairing from the signed-in AutoEye dashboard. Never paste a login code, seed or API key into chat.
- Camera flags describe what a camera saw. They do not say who was driving or whether a crime happened.
