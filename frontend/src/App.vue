<template>
  <router-view />
</template>

<style>
:root {
  color-scheme: light;
  --workspace-bg: #f4f6f3;
  --workspace-ink: #192723;
  --workspace-muted: #52645d;
  --workspace-line: #dce5de;
  --workspace-accent: #18624e;
  --workspace-dark: #15352d;
  --el-color-primary: #18624e;
  --el-color-primary-light-3: #3d806c;
  --el-color-primary-light-5: #74a391;
  --el-color-primary-light-7: #b3cfc3;
  --el-color-primary-light-8: #cce0d6;
  --el-color-primary-light-9: #e7f2eb;
  --el-color-primary-dark-2: #114b3b;
  --el-text-color-primary: #192723;
  --el-text-color-regular: #40534a;
  --el-text-color-secondary: #52645d;
  --el-border-color-light: #dce5de;
  --el-border-color-lighter: #e9eee9;
  --el-border-radius-base: 8px;
}
html, body, #app {
  min-height: 100%;
  margin: 0;
  font-family: Inter, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
  background: var(--workspace-bg);
  color: var(--workspace-ink);
}
*, *::before, *::after { box-sizing: border-box; }
button, input { font: inherit; }
a { color: var(--workspace-accent); text-underline-offset: 3px; }
:focus-visible { outline: 2px solid var(--workspace-accent); outline-offset: 4px; }
.el-card { --el-card-border-radius: 14px; }
.el-dialog { max-width: calc(100vw - 32px); --el-dialog-border-radius: 14px; }
.workspace-hero {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  color: #fff;
  background: radial-gradient(ellipse at 94% 0%, #336b57 0, transparent 55%), var(--workspace-dark);
  border-radius: 20px;
}
.workspace-hero::after {
  content: "";
  position: absolute;
  z-index: -1;
  inset: 0 0 0 52%;
  pointer-events: none;
  background: radial-gradient(circle, #c3ead2 1px, transparent 1.5px) 0 0 / 17px 17px;
  opacity: .28;
  mask-image: linear-gradient(90deg, transparent, black);
}
.workspace-hero h1 { margin: 0; font-size: clamp(27px, 3.5vw, 47px); line-height: 1.19; overflow-wrap: anywhere; }
.workspace-hero p { margin: 11px 0 0; color: #daeee2; line-height: 1.6; }
.workspace-kicker { font-size: 12px; font-weight: 650; letter-spacing: .08em; margin-bottom: 9px; }
.workspace-heading { margin: 0; font-size: clamp(23px, 3vw, 34px); line-height: 1.25; overflow-wrap: anywhere; }
.workspace-empty { padding: 24px; border: 1px dashed #c8d7ce; border-radius: 14px; background: #fff; }
</style>
