<script lang="ts">
  import { isMakoProzesseLive } from "$lib/mako-prozesse-gate";

  export let background = "bg-white";

  const showMakoProzesse = isMakoProzesseLive(new Date());
</script>

<footer class="flex items-center {background} relative">
  <div class="flex-1 flex justify-center p-[0.5em]">
    <div
      class="flex flex-wrap items-center justify-center text-sm text-black/70 text-center"
    >
      <a
        href="https://ahb-tabellen.hochfrequenz.app"
        target="_blank"
        rel="noopener noreferrer"
        style="font:14px/22px Roboto, sans-serif; line-height:1.5;"
        class="flex flex-row items-center rounded-full bg-ahb_tone text-white text-lg px-2 py-1 m-2
            ring-1
            ring-black/5
            hover:ring-black/10
            transition-all
            duration-300
            ease-in-out"
      >
        AHB-Tabellen
      </a>
      <a
        href="https://fristenkalender.hochfrequenz.app"
        target="_blank"
        rel="noopener noreferrer"
        style="font:14px/22px Roboto, sans-serif; line-height:1.5;"
        class="flex flex-row items-center rounded-full bg-fristenkalender_primary text-white text-lg px-2 py-1 m-2
            ring-1
            ring-black/5
            hover:ring-black/10
            transition-all
            duration-300
            ease-in-out"
      >
        Fristenkalender
      </a>
      <a
        href="https://bedingungsbaum.hochfrequenz.app"
        target="_blank"
        rel="noopener noreferrer"
        style="font:14px/22px Roboto, sans-serif; line-height:1.5;"
        class="flex flex-row items-center rounded-full bg-bedingungsbaum_primary text-white text-lg px-2 py-1 m-2
            ring-1
            ring-black/5
            hover:ring-black/10
            transition-all
            duration-300
            ease-in-out"
      >
        Bedingungsbaum
      </a>
      <a
        href="https://ebd.hochfrequenz.app"
        target="_blank"
        rel="noopener noreferrer"
        style="font:14px/22px Roboto, sans-serif; line-height:1.5;"
        class="flex flex-row items-center rounded-full bg-ebd_primary text-white text-lg px-2 py-1 m-2
            ring-1
            ring-black/5
            hover:ring-black/10
            transition-all
            duration-300
            ease-in-out"
      >
        Entscheidungsbaumdiagramme
      </a>
      {#if showMakoProzesse}
        <a
          href="https://mako-prozesse.hochfrequenz.app"
          target="_blank"
          rel="noopener noreferrer"
          style="font:14px/22px Roboto, sans-serif; line-height:1.5;"
          class="flex flex-row items-center rounded-full bg-mako_primary text-white text-lg px-2 py-1 m-2
            ring-1
            ring-black/5
            hover:ring-black/10
            transition-all
            duration-300
            ease-in-out"
        >
          MaKo-Prozesse
        </a>
      {/if}
    </div>
  </div>
</footer>
