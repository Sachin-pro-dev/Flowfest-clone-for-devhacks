import Script from "next/script";

export const metadata = {
  title: "FlowFest 2025 - Friday 8th August, Manchester, UK",
  description: "The No.1 Fest for Web Designers & Devs. Friday 8th August, Manchester, UK. Get Your Ticket for Community-Led Event of the Year.",
  openGraph: {
    title: "FlowFest 2025 - Friday 8th August, Manchester, UK",
    description: "The No.1 Fest for Web Designers & Devs. Friday 8th August, Manchester, UK. Get Your Ticket for Community-Led Event of the Year.",
    images: ["assets/cdn.prod.website-files.com/682310547ba9eeb97324a89e/68357d1994a113c63d8627e4_meta-image-flowfest.jpg"],
    type: "website",
  },
  twitter: {
    card: "summary_large_image",
    title: "FlowFest 2025 - Friday 8th August, Manchester, UK",
    description: "The No.1 Fest for Web Designers & Devs. Friday 8th August, Manchester, UK. Get Your Ticket for Community-Led Event of the Year.",
    images: ["assets/cdn.prod.website-files.com/682310547ba9eeb97324a89e/68357d1994a113c63d8627e4_meta-image-flowfest.jpg"],
  },
};

export default function RootLayout({ children }) {
  return (
    <html data-wf-domain="www.flowfest.co.uk" data-wf-page="682310547ba9eeb97324a89b" data-wf-site="682310547ba9eeb97324a89e">
      <head>
        <link rel="stylesheet" href="/assets/cdn.prod.website-files.com/682310547ba9eeb97324a89e/css/flowfest-2025.webflow.shared.9fa585608.css" />
        <link rel="shortcut icon" type="image/x-icon" href="/assets/cdn.prod.website-files.com/682310547ba9eeb97324a89e/68231b91a6b5c7afb9fbe7d1_favicon.png" />
        <link rel="apple-touch-icon" href="/assets/cdn.prod.website-files.com/682310547ba9eeb97324a89e/68231b96be71c66d360a35c7_webclip.png" />
        <Script id="head-inline-0" strategy="beforeInteractive" dangerouslySetInnerHTML={ { __html: "!function(o,c){var n=c.documentElement,t=\" w-mod-\";n.className+=t+\"js\",(\"ontouchstart\"in o||o.DocumentTouch&&c instanceof DocumentTouch)&&(n.className+=t+\"touch\")}(window,document);" } } />
        <Script id="head-inline-1" strategy="beforeInteractive" dangerouslySetInnerHTML={ { __html: "!function(c,h,i,m,p){m=c.createElement(h),p=c.getElementsByTagName(h)[0],m.async=1,m.src=i,p.parentNode.insertBefore(m,p)}(document,\"script\",\"https://chimpstatic.com/mcjs-connected/js/users/e5b663b6c56019dd3864261ea/a7cb558ecd6c59e5169dae928.js\");" } } />
      </head>
      <body data-yt-modal-status="not-active" className="body is--cursor" data-scrolling-direction="down" data-scrolling-started="false" data-navigation-status="not-active" data-barba="wrapper" data-theme-page="light" data-theme-nav="light" data-bg-nav="light">
        {children}
      </body>
    </html>
  );
}
