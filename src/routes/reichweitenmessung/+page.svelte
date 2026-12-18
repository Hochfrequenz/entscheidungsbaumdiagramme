<script lang="ts">
  import { onMount } from "svelte";

  import {
    getUmamiWebsiteId,
    isTrackingDisabled,
    setTrackingDisabled,
  } from "#lib/analytics.ts";
  import { browser } from "$app/env";
  import { goto } from "$app/navigation";
  import { resolve } from "$app/paths";

  // Opt-out page for the Umami measurement (HAPPS-10). It only exists while a website id is
  // configured (APP_UMAMI_WEBSITE_ID); without one it renders nothing and sends the visitor to
  // the start page. Read synchronously, before the first render, so the content never flashes.
  // The switch writes localStorage["umami.disabled"], which the tracker checks.
  const umamiConfigured = browser && Boolean(getUmamiWebsiteId());

  let disabled = false;
  let storageAvailable = true;

  onMount(() => {
    if (!umamiConfigured) {
      goto(resolve("/"), { replace: true });
      return;
    }
    try {
      disabled = isTrackingDisabled(window.localStorage);
    } catch {
      storageAvailable = false;
    }
  });

  function toggle() {
    try {
      setTrackingDisabled(window.localStorage, !disabled);
      disabled = isTrackingDisabled(window.localStorage);
    } catch {
      storageAvailable = false;
    }
  }
</script>

<svelte:head>
  <title>Reichweitenmessung - Entscheidungsbaumdiagramme</title>
</svelte:head>

{#if umamiConfigured}
  <section class="bg-primary flex-grow p-4 flex items-center justify-center">
    <div
      class="rounded-3xl bg-secondary p-6 sm:p-10 shadow-md w-full max-w-2xl min-w-0 text-black/70"
    >
      <h1 class="text-3xl pb-3">Reichweitenmessung</h1>

      <p class="mt-2">
        Um zu verstehen, welche Teile dieser App genutzt werden, und sie zu
        verbessern, messen wir die Reichweite mit
        <a class="underline hover:no-underline" href="https://umami.is">
          Umami
        </a>.
      </p>

      <h2 class="font-semibold uppercase tracking-wide mt-6 mb-2">
        Was gemessen wird
      </h2>
      <ul class="list-disc pl-6 space-y-1">
        <li>
          Umami ist selbst gehostet und läuft auf unseren Servern in
          Deutschland.
        </li>
        <li>
          Es werden keine Cookies gesetzt und keine IP-Adressen gespeichert.
        </li>
        <li>
          Besuche werden über eine pseudonyme Kennung zusammengefasst, die sich
          täglich ändert.
        </li>
        <li>
          Bildschirmauflösung und Spracheinstellung des Browsers werden nicht
          übertragen.
        </li>
        <li>
          Die Daten werden nicht an Dritte weitergegeben und nur zusammengefasst
          ausgewertet, um die App zu verbessern.
        </li>
        <li>
          Ist in Ihrem Browser „Do Not Track“ eingeschaltet, wird nichts
          gemessen.
        </li>
      </ul>

      <h2 class="font-semibold uppercase tracking-wide mt-6 mb-2">
        Messung abschalten
      </h2>
      {#if storageAvailable}
        <p data-testid="status">
          Die Reichweitenmessung ist in diesem Browser derzeit
          <strong>{disabled ? "deaktiviert" : "aktiviert"}</strong>.
        </p>
        <button
          type="button"
          class="mt-3 rounded-full bg-primary text-white px-5 py-2 shadow-md"
          aria-pressed={disabled}
          on:click={toggle}
        >
          Reichweitenmessung in diesem Browser {disabled
            ? "aktivieren"
            : "deaktivieren"}
        </button>
      {:else}
        <p>
          Ihr Browser erlaubt dieser Seite keinen lokalen Speicher, deshalb kann
          die Einstellung nicht gespeichert werden.
        </p>
      {/if}
      <p class="text-sm mt-3 opacity-70">
        Die Einstellung gilt nur für diese App und diesen Browser. Wenn Sie die
        Browserdaten löschen, ist die Messung wieder aktiv.
      </p>

      <p class="mt-6">
        Mehr dazu in unserer
        <a
          class="underline hover:no-underline"
          target="_blank"
          href="https://www.hochfrequenz.de/datenschutz/"
        >
          Datenschutzerklärung
        </a>.
      </p>
    </div>
  </section>
{/if}
