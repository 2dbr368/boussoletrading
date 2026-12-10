import {loadFont as loadSora} from '@remotion/google-fonts/Sora';
import {loadFont as loadDM} from '@remotion/google-fonts/DMSans';

export const sora = loadSora('normal', {weights: ['600', '700'], subsets: ['latin']}).fontFamily;
export const dm = loadDM('normal', {weights: ['400', '500', '700'], subsets: ['latin']}).fontFamily;

export const C = {
  bg: '#0A1A2F',
  card: '#10243F',
  line: '#223A5C',
  ink: '#E8EEF5',
  muted: '#A9BCD0',
  accent: '#E3B04B',
  accent2: '#F2C96B',
  up: '#4CC38A',
  down: '#E5675E',
};
