/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: false,
  // The Webflow runtime touches the DOM in ways React doesn't model;
  // strict-mode double-invocation can confuse its init. Disabled for safety.
};
module.exports = nextConfig;
