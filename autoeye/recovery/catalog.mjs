// Use the same public camera catalog as the map. Never request an image here.
import { loadCaltransSourcesFromOpenData } from '../../server/providers/cctv/sources.js'

process.env.CCTV_CALTRANS_DISTRICTS = '4'
process.env.CCTV_CALTRANS_MAX_SOURCES = '600'
console.log = console.error
const rows = await loadCaltransSourcesFromOpenData()
if (!rows.length) throw new Error('Caltrans catalog unavailable')
const cameras = rows
  .filter(({ lat, lon }) => lat >= 37.7 && lat <= 37.835 && lon >= -122.53 && lon <= -122.35)
  .map(({ id, name, lat, lon, snapshotUrl }) => ({ id, name, lat, lon, snapshotUrl }))
process.stdout.write(JSON.stringify(cameras))
