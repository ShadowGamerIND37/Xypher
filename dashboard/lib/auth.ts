/**
 * ╔══════════════════════════════════════════════════════════════════╗
 * ║                                                                  ║
 * ║   ░█▀▀░█▀█░█▀▄░█▀▀░█░█   ░█▀▄░█▀▀░█░█░█▀▀                     ║
 * ║   ░█░░░█░█░█░█░█▀▀░▄▀▄   ░█░█░█▀▀░▀▄▀░▀▀█                     ║
 * ║   ░▀▀▀░▀▀▀░▀▀░░▀▀▀░▀░▀   ░▀▀░░▀▀▀░░▀░░▀▀▀                     ║
 * ║                                                                  ║
 * ║           © 2026 ShadowGamerIND — All Rights Reserved               ║
 * ║                                                                  ║
 * ║   discord  ──  https://discord.gg/shadowgamerind                      ║
 * ║   youtube  ──  https://youtube.com/@ShadowGamerIND                   ║
 * ║   github   ──  https://github.com/ShadowGamerIND                        ║
 * ║                                                                  ║
 * ╚══════════════════════════════════════════════════════════════════╝
 */

import DiscordProvider from "next-auth/providers/discord";
import { AuthOptions } from "next-auth";
import type { JWT } from "next-auth/jwt";

async function refreshDiscordAccessToken(token: JWT): Promise<JWT> {
  if (!token.refreshToken || !process.env.DISCORD_CLIENT_ID || !process.env.DISCORD_CLIENT_SECRET) {
    return { ...token, error: "RefreshAccessTokenError" };
  }

  try {
    const response = await fetch("https://discord.com/api/oauth2/token", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({
        client_id: process.env.DISCORD_CLIENT_ID,
        client_secret: process.env.DISCORD_CLIENT_SECRET,
        grant_type: "refresh_token",
        refresh_token: String(token.refreshToken),
      }),
    });

    const refreshed = await response.json();
    if (!response.ok) {
      throw refreshed;
    }

    return {
      ...token,
      accessToken: refreshed.access_token,
      expiresAt: Math.floor(Date.now() / 1000) + Number(refreshed.expires_in ?? 604800),
      refreshToken: refreshed.refresh_token ?? token.refreshToken,
      error: undefined,
    };
  } catch (error) {
    console.error("Failed to refresh Discord access token:", error);
    return {
      ...token,
      error: "RefreshAccessTokenError",
    };
  }
}

export const authOptions: AuthOptions = {
  secret: process.env.NEXTAUTH_SECRET,
  session: {
    strategy: "jwt",
    maxAge: 30 * 24 * 60 * 60, // 30 days
  },
  providers: [
    DiscordProvider({
      clientId: process.env.DISCORD_CLIENT_ID || "",
      clientSecret: process.env.DISCORD_CLIENT_SECRET || "",
      authorization: { params: { scope: "identify guilds" } },
    }),
  ],
  callbacks: {
    async jwt({ token, account, profile, user }) {
      // Initial sign-in
      if (account) {
        return {
          ...token,
          id: (profile as { id?: string } | undefined)?.id ?? user?.id ?? token.sub,
          accessToken: account.access_token,
          refreshToken: account.refresh_token,
          expiresAt: account.expires_at ?? Math.floor(Date.now() / 1000) + 604800,
          error: undefined,
        };
      }

      // Token still valid (with 60s safety margin)
      if (!token.expiresAt || Date.now() < (Number(token.expiresAt) - 60) * 1000) {
        return token;
      }

      // Access token expired: refresh silently using refresh_token
      return refreshDiscordAccessToken(token);
    },
    async session({ session, token }) {
      if (session.user) {
        session.user.id = String(token.id ?? token.sub ?? "");
      }
      session.accessToken = typeof token.accessToken === "string" ? token.accessToken : undefined;
      session.error = typeof token.error === "string" ? token.error : undefined;
      return session;
    },
    async redirect({ url, baseUrl }) {
      // Normalize any trailing slash in NEXTAUTH_URL (e.g. https://site.vercel.app/)
      const cleanBase = baseUrl.replace(/\/+$/, "");

      if (url.startsWith("/")) {
        return `${cleanBase}${url}`;
      }

      try {
        const target = new URL(url);
        const base = new URL(cleanBase);
        if (target.origin === base.origin) {
          return target.toString();
        }
      } catch {
        // Fall through to dashboard
      }

      return `${cleanBase}/dashboard`;
    },
  },
  pages: {
    signIn: "/",
    error: "/",
  },
};
