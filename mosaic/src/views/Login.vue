<template>
  <div class="min-h-screen bg-[#f7f1ea] flex items-center justify-center px-4">
    <div class="w-full max-w-sm rounded-2xl bg-white p-8 shadow-sm">
      <div class="mb-8 flex items-center justify-center gap-3">
        <img :src="iconPath" alt="" class="h-12 w-12 rounded-xl" />
        <span class="text-2xl font-semibold text-[#1c1410]">Savor</span>
      </div>
      <form @submit.prevent="login" class="space-y-5">
        <div>
          <label for="email" class="mb-1 block text-sm font-medium text-[#1c1410]">Email atau nama pengguna</label>
          <input id="email" type="text" v-model="email" autocomplete="username" class="w-full rounded-xl border border-[#eadfd4] px-3 py-3 text-sm" />
        </div>
        <div>
          <label for="password" class="mb-1 block text-sm font-medium text-[#1c1410]">Kata sandi</label>
          <div class="relative">
            <input
              id="password"
              :type="showPassword ? 'text' : 'password'"
              v-model="password"
              autocomplete="current-password"
              class="w-full rounded-xl border border-[#eadfd4] px-3 py-3 pr-12 text-sm"
            />
            <button
              type="button"
              class="absolute inset-y-0 right-0 flex w-12 items-center justify-center text-[#6d5c52]"
              :aria-pressed="showPassword"
              :aria-label="showPassword ? 'Sembunyikan kata sandi' : 'Lihat kata sandi'"
              @click="showPassword = !showPassword"
            >
              <svg v-if="!showPassword" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" class="h-5 w-5 fill-none stroke-current" stroke-width="1.6">
                <path stroke-linecap="round" stroke-linejoin="round" d="M2.036 12.322a1.012 1.012 0 0 1 0-.639C3.423 7.51 7.36 4.5 12 4.5c4.638 0 8.573 3.007 9.963 7.178.07.207.07.431 0 .639C20.577 16.49 16.64 19.5 12 19.5c-4.638 0-8.573-3.007-9.963-7.178Z" />
                <path stroke-linecap="round" stroke-linejoin="round" d="M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z" />
              </svg>
              <svg v-else xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" class="h-5 w-5 fill-none stroke-current" stroke-width="1.6">
                <path stroke-linecap="round" stroke-linejoin="round" d="M3.98 8.223A10.477 10.477 0 0 0 1.934 12C3.226 16.338 7.244 19.5 12 19.5c.993 0 1.953-.138 2.863-.395M6.228 6.228A10.451 10.451 0 0 1 12 4.5c4.756 0 8.773 3.162 10.065 7.498a10.522 10.522 0 0 1-4.293 5.774M6.228 6.228 3 3m3.228 3.228 3.65 3.65m7.894 7.894L21 21m-3.228-3.228-3.65-3.65m0 0a3 3 0 1 0-4.243-4.243m4.242 4.242L9.88 9.88" />
              </svg>
            </button>
          </div>
        </div>
        <button class="w-full rounded-full bg-[#c45c26] px-4 py-3 text-sm font-semibold text-white hover:bg-[#9a4318]" type="submit">
          Masuk
        </button>
      </form>
    </div>
  </div>
</template>
<script>
export default {
  data() {
    return {
      email: null,
      password: null,
      showPassword: false,
      iconPath: "/assets/ury/savor/icon.png",
    };
  },
  inject: ["$auth"],
  async mounted() {
    if (this.$route?.query?.route) {
      this.redirect_route = this.$route.query.route;
      this.$router.replace({ query: null });
    }
  },
  methods: {
    async login() {
      if (this.email && this.password) {
        let res = await this.$auth.login(this.email, this.password);
        if (res) {
          this.$router.push({ name: "Dashboard" });
        }
      }
    },
  },
};
</script>
