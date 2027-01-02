<!-- Test fixture: the logout button where the /ebd page puts it, in the header's menu. -->
<script lang="ts">
  import AuthButton from "#lib/components/shared/auth-button.svelte";
  import Header from "#lib/components/shared/header.svelte";

  const noop = () => {};
</script>

<Header
  selectedFormatVersion="FV2610"
  selectedEbd="E_0003"
  ebdList={[
    { ebd_code: "E_0003", ebd_name: "E_0003 Test", pruefidentifikatoren: [] },
    { ebd_code: "E_0004", ebd_name: "E_0004 Test", pruefidentifikatoren: [] },
  ]}
  onFormatVersionSelect={noop}
  onEbdSelect={noop}
  onRoleSelect={noop}
  onChapterSelect={noop}
  onSectionSelect={noop}
>
  <AuthButton slot="actions" />
</Header>
