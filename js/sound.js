// =====================================================================
// WASTELAND FOLEY: procedural Web Audio, no sample files.
// Loads after shell.js and builds on its audio()/tone()/burst()/noiseBuf() helpers. audio() returns null unless the tabletop
// radio (Sound effects) is on and the browser has allowed audio, so everything here is silent when the radio is off.
// =====================================================================
(function(){
  // a short enveloped noise burst, filtered. Unlike burst() it has a fast attack and a flat-then-fall shape, so it reads as a "flick".
  function flick(a,t,dur,freq,q,vol,type){
    const n=Math.max(8,Math.floor(a.sampleRate*dur)),b=a.createBuffer(1,n,a.sampleRate),d=b.getChannelData(0);
    for(let i=0;i<n;i++){const k=i/n;d[i]=(Math.random()*2-1)*Math.min(1,k*14)*Math.pow(1-k,1.6);}
    const s=a.createBufferSource();s.buffer=b;const f=a.createBiquadFilter();f.type=type||'bandpass';f.frequency.value=freq;f.Q.value=q;
    const g=a.createGain();g.gain.value=vol;s.connect(f).connect(g).connect(a.destination);s.start(t);
  }
  // pink-ish noise (Paul Kellet's filter), used for wind and radio static
  function pinkBuf(a,dur){
    const n=Math.floor(a.sampleRate*dur),b=a.createBuffer(1,n,a.sampleRate),d=b.getChannelData(0);let b0=0,b1=0,b2=0,b3=0,b4=0,b5=0,b6=0;
    for(let i=0;i<n;i++){const w=Math.random()*2-1;b0=.99886*b0+w*.0555179;b1=.99332*b1+w*.0750759;b2=.969*b2+w*.153852;b3=.8665*b3+w*.3104856;b4=.55*b4+w*.5329522;b5=-.7616*b5-w*.016898;
      d[i]=(b0+b1+b2+b3+b4+b5+b6+w*.5362)*.11;b6=w*.115926;}
    return b;
  }
  // a pinging metal bell: a few inharmonic partials with a quick exponential decay
  function ping(a,t,f,dur,vol){
    for(const [m,v] of [[1,1],[1.51,.45],[2.12,.25]]){
      const o=a.createOscillator(),g=a.createGain(),bp=a.createBiquadFilter();o.type='sine';o.frequency.value=f*m;bp.type='bandpass';bp.frequency.value=f*m;bp.Q.value=14;
      g.gain.setValueAtTime(0.0001,t);g.gain.exponentialRampToValueAtTime(vol*v,t+.002);g.gain.exponentialRampToValueAtTime(0.0001,t+dur);o.connect(bp).connect(g).connect(a.destination);o.start(t);o.stop(t+dur+.02);
    }
  }
  const FOLEY={
    // card dealt or played: a crisp 35ms paper flick
    paper(a,t,soft){flick(a,t,.035,3200,.9,.7*soft);flick(a,t+.004,.03,6200,1.4,.25*soft,'highpass');},
    // Jack: low-end punch + sharp crack, then the casing rings off the table 120ms later
    gunshot(a,t,soft){
      tone(a,t,150,.14,'sine',.5*soft,38);                       // chest punch
      flick(a,t,.06,1800,.5,.8*soft,'highpass');                  // crack
      flick(a,t+.01,.22,280,.6,.45*soft,'lowpass');               // body / room
      this.brass(a,t+.12,soft);
    },
    brass(a,t,soft){ping(a,t,4200,.28,.16*soft);ping(a,t+.004,6800,.2,.1*soft);},
    // radiation: Poisson-distributed Geiger clicks for ~600ms (exponential gaps, mean ~10ms, ramping off a little)
    geiger(a,t,soft){
      let at=0;const dur=.6;
      while(at<dur){
        const rate=110*(1-.45*at/dur);at+=-Math.log(1-Math.random())/rate;if(at>=dur)break;
        flick(a,t+at,.001+Math.random()*.002,1800+Math.random()*2600,3+Math.random()*3,(.5+Math.random()*.5)*soft);
      }
    },
    // King stamp / SOLD: deep sub-thump 90Hz -> 40Hz and a mechanical latch click
    thud(a,t,soft){tone(a,t,90,.32,'sine',.6*soft,40);flick(a,t,.1,160,.7,.5*soft,'lowpass');flick(a,t+.012,.012,2800,5,.5*soft);flick(a,t+.05,.01,1900,6,.3*soft);},
    // toggling the tabletop radio: a 200ms low-passed pink hiss that swells and falls, like wind in the dial
    static(a,t,soft){
      const s=a.createBufferSource();s.buffer=pinkBuf(a,.24);const f=a.createBiquadFilter();f.type='lowpass';f.frequency.setValueAtTime(700,t);f.frequency.linearRampToValueAtTime(1500,t+.1);f.frequency.linearRampToValueAtTime(500,t+.2);
      const g=a.createGain();g.gain.setValueAtTime(0.0001,t);g.gain.linearRampToValueAtTime(.55*soft,t+.05);g.gain.linearRampToValueAtTime(0.0001,t+.2);s.connect(f).connect(g).connect(a.destination);s.start(t);s.stop(t+.22);
    }
  };
  // foley(kind, by): `by==='a'` (the dealer) plays a touch quieter, like sfx(). Safe to call any time: no-ops when sound is off.
  window.foley=function(kind,by){
    const a=audio();if(!a||!FOLEY[kind])return;
    try{FOLEY[kind](a,a.currentTime+.005,by==='a'?.6:1);}catch(e){}
  };
  // route the new sounds through the existing sfx() names so every call site already in the game picks them up
  const MAP={snap:'paper',face:'paper',bust:'geiger',stamp:'thud',brass:'brass',gunshot:'gunshot',geiger:'geiger',thud:'thud',wind:'static',paper:'paper'};
  const base=sfx;
  sfx=function(kind,by){
    const m=MAP[kind];
    if(m){foley(m,by);if(kind==='face')base(kind,by);else if(kind==='bust')base(kind,by);return;}
    return base(kind,by);
  };
  // radio toggle: hiss on both turning it on and switching it off (the click handler sets the option, so play before it goes quiet)
  document.addEventListener('click',e=>{
    const b=e.target.closest&&e.target.closest('[data-opt^="sound:"]');if(!b)return;
    const turningOn=b.dataset.opt==='sound:true';
    if(turningOn){setTimeout(()=>foley('static'),30);}   // option is set by the app's own handler first, then the hiss plays
    else foley('static');                              // still on right now: hiss, then the app switches sound off
  },true);
})();
