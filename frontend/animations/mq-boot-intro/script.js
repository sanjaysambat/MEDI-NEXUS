const particleLayer = document.getElementById('particles');
const progressFill = document.getElementById('progressFill');
const progressValue = document.getElementById('progressValue');
const statusText = document.getElementById('statusText');

function createParticles() {
  const total = 38;

  for (let i = 0; i < total; i += 1) {
    const particle = document.createElement('span');
    particle.className = 'particle';

    const size = Math.random() * 5 + 2;
    const x = Math.random() * 100;
    const y = Math.random() * 100;
    const delay = Math.random() * 3.5;
    const duration = Math.random() * 4 + 4;

    particle.style.width = `${size}px`;
    particle.style.height = `${size}px`;
    particle.style.left = `${x}%`;
    particle.style.top = `${y}%`;
    particle.style.animationDelay = `${delay}s`;
    particle.style.animationDuration = `${duration}s`;

    particleLayer.appendChild(particle);
  }
}

function updateLoader(progress) {
  const clamped = Math.min(Math.max(progress, 0), 100);
  progressFill.style.width = `${clamped}%`;
  progressValue.textContent = `${Math.round(clamped)}%`;

  if (clamped < 34) {
    statusText.textContent = 'INITIALIZING';
  } else if (clamped < 68) {
    statusText.textContent = 'SYNCING';
  } else if (clamped < 100) {
    statusText.textContent = 'READY';
  } else {
    statusText.textContent = 'LIVE';
  }
}

function runIntroSequence() {
  let progress = 0;
  const interval = setInterval(() => {
    progress += Math.random() * 3.2 + 1.4;
    if (progress > 100) progress = 100;

    updateLoader(progress);

    if (progress >= 100) {
      clearInterval(interval);
      document.querySelector('.intro-panel').style.transform = 'scale(1.02)';
      document.querySelector('.logo-core__mark').style.filter = 'drop-shadow(0 0 18px rgba(103, 232, 249, 0.9))';
      document.querySelector('.progress-bar__fill').style.boxShadow = '0 0 20px rgba(103, 232, 249, 0.9)';

      setTimeout(() => {
        document.body.style.opacity = '1';
        document.body.style.transform = 'scale(1)';
      }, 250);
    }
  }, 90);
}

window.addEventListener('DOMContentLoaded', () => {
  createParticles();
  updateLoader(0);
  runIntroSequence();
});
