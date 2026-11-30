<template>
  <div
    class="profile-empty-illustration"
    role="status"
    :aria-label="label"
  >
    <svg viewBox="0 0 560 360" fill="none" aria-hidden="true">
      <g class="profile-empty-illustration__sketch" stroke-linecap="round" stroke-linejoin="round">
        <template v-if="icon === 'document'">
          <path class="detail" d="M147 89C147 78 153 73 163 73C232 71 317 74 385 72C397 72 404 78 404 89L404 121" />
          <path class="outline" d="M145 90C212 88 301 92 365 90L412 136C411 171 411 217 412 253C412 265 406 272 394 272C310 270 235 274 144 272C132 272 125 265 125 253C126 207 123 153 125 109C125 97 132 90 145 90Z" />
          <path class="echo" d="M146 94C215 92 305 96 363 94L408 138C407 174 407 219 408 252C408 262 403 268 393 268C308 266 234 270 145 268C134 268 129 262 129 252C130 208 127 153 129 110C129 100 135 94 146 94Z" />
          <path class="outline" d="M365 90C366 102 365 114 366 124C366 132 370 136 379 136C390 137 402 135 412 136" />
          <path class="title-line" d="M163 136C194 134 243 137 280 135" />
          <path class="text-line" d="M163 164C224 162 288 166 350 163M163 189C218 191 277 187 329 189M163 214C203 211 246 215 286 213" />
        </template>
        <template v-else>
          <path class="outline" d="M146 84C212 81 331 85 389 83C403 83 412 92 412 107C413 151 410 210 412 249C413 264 404 273 389 273C328 271 204 275 145 273C130 273 122 264 123 249C124 209 121 147 123 107C123 94 132 85 146 84Z" />
          <path class="echo" d="M148 88C214 85 328 89 388 87C400 87 408 95 408 108C409 151 406 210 408 248C409 261 401 269 388 269C325 267 205 271 147 269C134 269 126 261 127 248C128 208 125 148 127 109C127 97 135 89 148 88Z" />
          <path class="detail" d="M155 128C174 127 207 129 227 128C233 128 237 132 237 138L236 219C236 225 232 229 226 229C207 228 173 231 154 229C148 229 145 225 145 219L146 138C146 132 149 129 155 128Z" />
          <path class="outline" d="M191 146C200 146 207 153 207 162C206 171 200 178 191 178C182 178 175 171 175 162C175 153 182 146 191 146ZM164 210C165 194 176 186 191 186C206 186 217 194 218 210C203 211 179 210 164 210Z" />
          <path class="title-line" d="M259 149C286 147 317 150 352 148" />
          <path class="text-line" d="M259 176C283 175 320 178 374 175M259 199C279 201 311 198 339 199" />
        </template>
        <path class="accent" d="M390 219C407 217 422 230 423 247C424 264 411 279 394 280C377 281 363 269 362 252C360 235 373 221 390 219ZM415 272C428 285 438 296 451 308M418 269C431 282 442 293 454 305L451 308" />
        <path class="accent-echo" d="M390 223C405 221 418 232 419 247C420 262 409 275 394 276C379 277 367 266 366 251C365 236 375 225 390 223Z" />
        <path class="spark" d="M108 121C107 128 109 135 108 142M98 132C105 131 112 133 118 131M447 110V121M442 116H452" />
      </g>
    </svg>
  </div>
</template>

<script setup>
defineProps({
  label: { type: String, required: true },
  icon: { type: String, default: 'person' },
});
</script>

<style scoped>
.profile-empty-illustration {
  display: grid;
  flex: 1;
  min-height: 0;
  place-items: center;
  overflow: hidden;
  background: var(--pm-viewer-surface);
}
.profile-empty-illustration svg {
  width: clamp(min(100%, 250px), 56%, 440px);
  max-height: min(58vh, 430px);
  animation: profile-empty-illustration-arrive var(--pm-duration-slow) var(--pm-easing-decel) both;
}
.profile-empty-illustration__sketch { transform: rotate(0.45deg); transform-origin: 280px 180px; }
.outline { stroke: color-mix(in srgb, var(--pm-text) 25%, transparent); stroke-width: 1.75; }
.echo { stroke: color-mix(in srgb, var(--pm-text) 8%, transparent); stroke-width: 1.15; }
.detail { stroke: color-mix(in srgb, var(--pm-text) 16%, transparent); stroke-width: 1.5; }
.title-line { stroke: color-mix(in srgb, var(--pm-text) 27%, transparent); stroke-width: 6.5; }
.text-line { stroke: color-mix(in srgb, var(--pm-text) 14%, transparent); stroke-width: 4.6; }
.accent { stroke: color-mix(in srgb, var(--pm-accent) 42%, transparent); stroke-width: 1.9; }
.accent-echo { stroke: color-mix(in srgb, var(--pm-accent) 13%, transparent); stroke-width: 1.05; }
.spark { stroke: color-mix(in srgb, var(--pm-accent) 34%, transparent); stroke-width: 1.55; }

@keyframes profile-empty-illustration-arrive {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}
</style>
