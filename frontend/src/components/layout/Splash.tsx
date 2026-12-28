"use client";

import { useEffect, useState } from "react";
import { AnimatePresence } from "framer-motion";

import { MediNexusLogoReveal } from "@/components/brand/MediNexusLogoReveal";

export function Splash() {
  const [show, setShow] = useState(false);

  useEffect(() => {
    const hasSeenIntro = sessionStorage.getItem("mn-intro-complete");
    if (hasSeenIntro === "1") {
      setShow(false);
      return;
    }

    setShow(true);
  }, []);

  const handleComplete = () => {
    sessionStorage.setItem("mn-intro-complete", "1");
    setShow(false);
  };

  const handleSkip = () => {
    sessionStorage.setItem("mn-intro-complete", "1");
    setShow(false);
  };

  return (
    <AnimatePresence>
      {show && <MediNexusLogoReveal duration={5600} onComplete={handleComplete} onSkip={handleSkip} />}
    </AnimatePresence>
  );
}
