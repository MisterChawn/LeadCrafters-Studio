import React from 'react';
import { Composition, Still } from 'remotion';
import { FromEnquiryToBooked, PILOT_FRAMES, PilotProps } from './pilot/FromEnquiryToBooked';
import { Cover } from './pilot/Cover';
import { IntegrationShotcraft, IntegrationRemotionSmoke, IntegrationOpuscarSeam } from './tests/Integration';

const pilotDefaults: PilotProps = { hook: 'A', withAudio: true };

export const RemotionRoot: React.FC = () => (
  <>
    <Composition id="FromEnquiryToBooked" component={FromEnquiryToBooked} width={1080} height={1920} fps={30} durationInFrames={PILOT_FRAMES} defaultProps={pilotDefaults} />
    <Composition id="AltOpening" component={FromEnquiryToBooked} width={1080} height={1920} fps={30} durationInFrames={180} defaultProps={{ hook: 'B', withAudio: false } as PilotProps} />
    <Still id="Cover" component={Cover} width={1080} height={1920} defaultProps={{ line: 'Who replies|while you work?' }} />
    <Composition id="IntegrationRemotionSmoke" component={IntegrationRemotionSmoke} width={1080} height={1920} fps={30} durationInFrames={45} />
    <Composition id="IntegrationShotcraft" component={IntegrationShotcraft} width={1080} height={1920} fps={30} durationInFrames={120} />
    <Composition id="IntegrationOpuscarSeam" component={IntegrationOpuscarSeam} width={1080} height={1920} fps={30} durationInFrames={60} />
  </>
);
