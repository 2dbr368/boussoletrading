import {Composition} from 'remotion';
import {FedDollar, TOTAL_FRAMES} from './FedDollar';

export const RemotionRoot: React.FC = () => (
  <Composition
    id="FedDollar"
    component={FedDollar}
    durationInFrames={TOTAL_FRAMES}
    fps={30}
    width={1080}
    height={1920}
  />
);
