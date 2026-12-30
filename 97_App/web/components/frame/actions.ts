"use client";

import { createContext, useContext } from "react";

/** What the frame does for a page: opens "What is new", the size of the words, and begins the weekly round. */
export interface FrameActions { news: () => void; sizes: () => void; round: () => void }
export const FrameContext = createContext<FrameActions>({ news: () => {}, sizes: () => {}, round: () => {} });
export const useFrame = () => useContext(FrameContext);
