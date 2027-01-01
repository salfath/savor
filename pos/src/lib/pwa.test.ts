import { POS_SW_PATH, POS_SW_SCOPE } from './pwa';

if (POS_SW_PATH !== '/pos/sw.js') {
  throw new Error(`unexpected SW path: ${POS_SW_PATH}`);
}

if (POS_SW_SCOPE !== '/pos/') {
  throw new Error(`unexpected SW scope: ${POS_SW_SCOPE}`);
}

console.log('pwa constants ok');
