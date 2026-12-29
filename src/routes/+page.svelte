<script lang="ts">
  import "$src/app.scss";

  import { IconLogin } from "#lib/components/index.ts";
  import { goto } from "$app/navigation";
  import { resolve } from "$app/paths";
  import auth from "$src/auth/authService";
  import { isAuthenticated, loginError } from "$src/store";

  // On small phones the message would otherwise appear below the fold. The parent is scrolled so
  // that the button to try again comes into view with it.
  function bringIntoView(message: HTMLElement) {
    message.parentElement?.scrollIntoView({ block: "nearest" });
  }

  async function checkAuthentication() {
    loginError.set(null);
    if ($isAuthenticated) {
      goto(resolve("/ebd"));
    } else if (!(await auth.loginWithRedirect())) {
      loginError.set(auth.canStartLoginWithStorage() ? "start" : "storage");
    }
  }
</script>

<section class="bg-primary flex-grow p-4 flex items-center justify-center">
  <div class="rounded-3xl bg-secondary p-8 sm:p-12 shadow-md w-full max-w-2xl">
    <h1 class="text-3xl text-black/70 pb-5 break-all">
      Entscheidungsbaumdiagramme
    </h1>
    <h2
      class="flex text-lg border-b-2 border-primary text-black/70 pb-3 mb-5 uppercase"
    >
      als Diagramme
    </h2>
    <p
      class="text-black/70 space-y-3 border-b-2 border-dashed border-primary pb-5"
    >
      Wer mit den vom BDEW unter
      <a href="https://bdew-mako.de" class="text-base pt-[20px] text-primary">
        bdew-mako.de
      </a>
      veröffentlichten Entscheidungsbaumdiagrammen (EBDs) arbeitet weiß: Die tabellarische
      Form ist sperrig und mindestens unübersichtlich. Unsere automatisch generierten
      EBDs von Hochfrequenz sind hingegen echte Diagramme - lesbar, übersichtlich
      und nutzungsfreundlich.
    </p>
    <div class="text-hf-weiches-schwarz text-sm mt-5 opacity-50 italic">
      <span class="font-medium">DISCLAIMER:</span> Wir geben unser Bestes, dass alle
      Daten korrekt und vollständig sind – können aber trotzdem nicht ausschließen,
      dass sich vereinzelt Fehler einschleichen.
    </div>
    <p
      class="flex justify-center text-sm border-secondary pb-3 mb-5 uppercase"
    ></p>
    <div class="mt-6 sm:mt-10 flex scroll-mb-4 flex-col items-center gap-4">
      {#if $loginError}
        <p role="alert" use:bringIntoView class="text-center text-red-800">
          {#if $loginError === "start"}
            Die Anmeldung konnte nicht gestartet werden. Bitte öffne die Seite
            über eine sichere Verbindung (https) in einem aktuellen Browser und
            versuche es noch einmal.
          {:else if $loginError === "storage"}
            Die Anmeldung konnte nicht gestartet werden, weil dein Browser das
            Speichern von Website-Daten blockiert. Bitte erlaube Cookies und
            Website-Daten für diese Seite und versuche es noch einmal.
          {:else}
            Die Anmeldung konnte nicht abgeschlossen werden. Bitte versuche es
            noch einmal.
          {/if}
        </p>
      {/if}
      <button
        on:click={checkAuthentication}
        class="flex flex-row items-center gap-2 rounded-full bg-primary text-white px-5 py-2 shadow-md no-underline"
      >
        <IconLogin />
        {$loginError === "start" || $loginError === "storage"
          ? "Erneut versuchen"
          : "Jetzt öffnen"}
      </button>
    </div>
  </div>
</section>
