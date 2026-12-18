import { createStandaloneApplication } from './standalone/application.js';
import { startPageLocale } from './i18n/page.js';
import { describeError } from './app/errors.js';
import { t } from './i18n/index.js';
import { PHOTON_SETTING as photonSetting } from './search/photonSetting.js';

// The page's language loads before any view renders: its catalog, then the
// application that renders in it.
const application = startPageLocale(document).then(() =>
  createStandaloneApplication({
    googleApiKey: import.meta.env.GOOGLE_MAPS_API_KEY,
    cesiumToken: import.meta.env.CESIUM_ION_TOKEN,
    geospatial:
      photonSetting === undefined
        ? {}
        : { endpoints: { photon: photonSetting } },
    allowQaRegistration: import.meta.env.DEV,
  }),
);

// AutoEye: start the overlay shell when requested (?autoeye=… or an ASI:One #t= link).
// The token is read and stripped from the URL before the application starts.
const autoEyeLink = location.hash.match(/(?:^#|&)t=([A-Za-z0-9_-]{16,200})/)?.[1] ?? null;
if (autoEyeLink) history.replaceState(history.state, '', location.pathname + location.search);
const autoEyeRequested = autoEyeLink !== null || new URLSearchParams(location.search).has('autoeye');
if (autoEyeRequested)
  import('./autoeye/mount.js')
    .then((m) => m.mountAutoEye(autoEyeLink))
    .catch((error) => console.error('AutoEye failed to start:', error));

application
  .then((app) => app.start())
  .catch((error) => {
    console.error("God's Eye View initialization failed:", error);
    const loaderStatus = document.querySelector(
      '#loading-screen .loader-status',
    );
    loaderStatus.textContent = t('Error: {message}', {
      message: describeError(error),
    });
    loaderStatus.style.color = '#ff4444';
  });
