import { createRouter, createWebHashHistory, type RouteRecordRaw } from "vue-router";

const routes: Array<RouteRecordRaw> = [
  {
    path: "/",
    name: "Home",
    component: () => import("../views/Home.vue"),
    meta: {
      keepAlive: true,
      requiresFrontEndAuth: true,
      footerBg: "#F6FAFF",
    },
  },
  {
    path: "/Playground",
    name: "Playground",
    component: () => import("../views/Playground.vue"),
    meta: {
      keepAlive: false,
      requiresFrontEndAuth: true,
      footerBg: "#fff",
    },
  },
  {
    path: "/PlaygroundPage",
    name: "PlaygroundPage",
    component: () => import("../views/PlaygroundPage.vue"),
    meta: {
      keepAlive: false,
      requiresFrontEndAuth: true,
      footerBg: "#fff",
    },
  },
  {
    path: "/CryptoPlatform",
    name: "CryptoPlatform",
    component: () => import("../views/CryptoPlatform.vue"),
    meta: {
      keepAlive: false,
      requiresFrontEndAuth: true,
      footerBg: "#fff7eb",
    },
  },
];

const router = createRouter({
  history: createWebHashHistory(),
  routes,
});

// Front-end auth placeholder retained for future release gating.
// router.beforeEach((to, from, next) => {
//   if (!!to.meta && to.meta.requiresFrontEndAuth === false) {
//     next();
//     return;
//   }
//   if (!sessionStorage.getItem("token")) {
//     next({
//       name: "Login",
//       query: { redirect: to.fullPath },
//     });
//   } else {
//     next();
//   }
// });

export default router;
