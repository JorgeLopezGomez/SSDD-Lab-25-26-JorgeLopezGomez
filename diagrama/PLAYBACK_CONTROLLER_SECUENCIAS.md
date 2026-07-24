# Diagramas de Secuencia: PlaybackController (Completo)

## Índice
1. [play()](#1-play)
2. [stop()](#2-stop)
3. [pause()](#3-pause)
4. [get_status()](#4-get_status)
5. [next()](#5-next)
6. [previous()](#6-previous)
7. [set_repeat()](#7-set_repeat)

---

## 1. play()

### Diagrama de secuencia

[![](https://mermaid.ink/img/pako:eNp1lO1q2zAUhm9F6FcKbpY1cdOYESjpCGN4CzHsxwgYxTp1RGzJk6XSD3oxu4ZdQm9sR_5Kkzr-EWLpec95z9GRX2iiONCAlvDHgkzgTrBUs3wjCT4F00YkomDSkHBBWElC4IItlDRaZT3MumPWIDno4MtWf5qvMva0Zcm-0WWgP0qjKHTaCBKrITIaWB4yydI-Noy6NBHohz5kuXLIsjQutwNqJFxczufhOiC6sjcscHdwUe_Vvz-UAaIwJnHYL9DiXiSMYHPIjj1V5RiNtZCE6ZRx9V7LMkO-lubtL1qxZbf5MewaSpsD4VByqNkDGa7R4nIVkKJyPtQV25psCFfFIiA_v9erkJXQZdaYmCissNCK20RgpWeN3G41EGnhQZGy6vmJDzyVgKgCZFxvD6raY8Hf2UHG2YmOwLisDrLjvabjx9IwumyTtKW0EZtzer98rggcq3uRWs3wTLLMDVp5UkZFoS2SgomTnZX7eKfU_qSpR21PmqAwONZ4hxGI4XGHZ2eAVzsXff5cxIO_QhSQCQlVDDx6ZrlQfQX2utF57F6xwzjo5eBsvm8SbwHrBiARb_9kX5JMqYLcoS-J6jO0e5arpoXnu3c8MI6rSqvpQa0pxTOcSA6jcyJpx-c0xWFebh28cOzHkI3dc0h9f1yn-ggc0-ZSSU49mmrBaWC0BY_moHPmXumLQzbU7CCHDQ3wL2d6v6Eb-Yoa_AL9VipvZVrZdEeDe4a31KO24My0n9lutb4dC2WlocF4UsWgwQt9xLfpdHjlX1_fjCezz7PJzdijTzTwJ8PR2Mdlfzaa-VfTkf_q0ecq62h4M_Vf_wPy988p?type=png)](https://mermaid.ai/live/edit#pako:eNp1lO1q2zAUhm9F6FcKbpY1cdOYESjpCGN4CzHsxwgYxTp1RGzJk6XSD3oxu4ZdQm9sR_5Kkzr-EWLpec95z9GRX2iiONCAlvDHgkzgTrBUs3wjCT4F00YkomDSkHBBWElC4IItlDRaZT3MumPWIDno4MtWf5qvMva0Zcm-0WWgP0qjKHTaCBKrITIaWB4yydI-Noy6NBHohz5kuXLIsjQutwNqJFxczufhOiC6sjcscHdwUe_Vvz-UAaIwJnHYL9DiXiSMYHPIjj1V5RiNtZCE6ZRx9V7LMkO-lubtL1qxZbf5MewaSpsD4VByqNkDGa7R4nIVkKJyPtQV25psCFfFIiA_v9erkJXQZdaYmCissNCK20RgpWeN3G41EGnhQZGy6vmJDzyVgKgCZFxvD6raY8Hf2UHG2YmOwLisDrLjvabjx9IwumyTtKW0EZtzer98rggcq3uRWs3wTLLMDVp5UkZFoS2SgomTnZX7eKfU_qSpR21PmqAwONZ4hxGI4XGHZ2eAVzsXff5cxIO_QhSQCQlVDDx6ZrlQfQX2utF57F6xwzjo5eBsvm8SbwHrBiARb_9kX5JMqYLcoS-J6jO0e5arpoXnu3c8MI6rSqvpQa0pxTOcSA6jcyJpx-c0xWFebh28cOzHkI3dc0h9f1yn-ggc0-ZSSU49mmrBaWC0BY_moHPmXumLQzbU7CCHDQ3wL2d6v6Eb-Yoa_AL9VipvZVrZdEeDe4a31KO24My0n9lutb4dC2WlocF4UsWgwQt9xLfpdHjlX1_fjCezz7PJzdijTzTwJ8PR2Mdlfzaa-VfTkf_q0ecq62h4M_Vf_wPy988p)

### Flujo detallado

| Paso | Componente | Acción |
|------|-----------|--------|
| 1 | MediaRender | Verifica que hay track cargado |
| 2a | MediaRender | Si estaba pausado: reanuda y retorna |
| 2b | MediaRender | Si estaba parado: abre stream autenticado |
| 3 | SecureStreamManager | Delega en MediaServer |
| 4 | MediaServer | Crea StreamedFile y lo registra |
| 5 | MediaRender | Crea hooks para callbacks |
| 6 | GstPlayer | Inicia reproducción |
| 7 | Loop continuo | Obtiene chunks hasta fin de pista |
| 8 | track_exhausted_hook | Si hay playlist: avanza a siguiente |

### Estados posibles

```
STOPPED ──play()──> PLAYING (si estaba parado)
PAUSED ──play()──> PLAYING (reanuda)
```

---

## 2. stop()

### Diagrama de secuencia

[![](https://mermaid.ink/img/pako:eNp1k8Fu2kAQhl9ltadEIpQGHGBVcXFUKrVuEa56qJDQ4B3IKvauO15HpYiH6QP01Efgxbprxw5Q4gPY43_m_8Yzu-OJkcgFL_BHiTrBewUbgmyhmbtyIKsSlYO2LAoZFCxCqSA02pJJL2jmrWaOWiKJdyt6M5mlsF1B8viclyL9nxrHkc-NMSkJY0sIWQQaNpe0UdzaxEhPlyTTmZdMC-u9vaCWROHNZBLNBaMKr1tYk19d1-_q38_GIjOuJvOyUCERsKLiYahZ4fyUNHScAqllH2B7iZ1BaVE7KpCmFlcUc0fhGhYsSU2By7p8w-Ev99KDxqeK5Wq7rMGv6r-lkkdJR-hxi17joHyvUnxN-klluQIGiVVPjVdxhBvfNLxfPp4yPn_NJoxpgSxW-qXtRB3-6rPOz9u62ExtelJcy9cHdY9WoUY315yMLBPbjKhynM4Ey6tFOJn4SwkvaErkKsdUaaxW9xskhz_AVuV63azZdHZO1jr5eHgePwX9Su4g-E9dQuq2iWVuW71t5eYZr65Zato-FB1-M4mFRKa0W27DO3xDSnJhqcQOz5Ay8I98590W3D5ghgsu3K0Eelzwhd67HHcovhuTNWlkys0DF2twA-vwMpdgm5PfRuuphKbUlov-qKrBxY7_dE_DYfc2uLsb9Qfjt-PBqN_hWy6CQbfXD1w4GPfGwe2wF-w7_Ffl2uuOhsH-HyeeaMc?type=png)](https://mermaid.ai/live/edit#pako:eNp1k8Fu2kAQhl9ltadEIpQGHGBVcXFUKrVuEa56qJDQ4B3IKvauO15HpYiH6QP01Efgxbprxw5Q4gPY43_m_8Yzu-OJkcgFL_BHiTrBewUbgmyhmbtyIKsSlYO2LAoZFCxCqSA02pJJL2jmrWaOWiKJdyt6M5mlsF1B8viclyL9nxrHkc-NMSkJY0sIWQQaNpe0UdzaxEhPlyTTmZdMC-u9vaCWROHNZBLNBaMKr1tYk19d1-_q38_GIjOuJvOyUCERsKLiYahZ4fyUNHScAqllH2B7iZ1BaVE7KpCmFlcUc0fhGhYsSU2By7p8w-Ev99KDxqeK5Wq7rMGv6r-lkkdJR-hxi17joHyvUnxN-klluQIGiVVPjVdxhBvfNLxfPp4yPn_NJoxpgSxW-qXtRB3-6rPOz9u62ExtelJcy9cHdY9WoUY315yMLBPbjKhynM4Ey6tFOJn4SwkvaErkKsdUaaxW9xskhz_AVuV63azZdHZO1jr5eHgePwX9Su4g-E9dQuq2iWVuW71t5eYZr65Zato-FB1-M4mFRKa0W27DO3xDSnJhqcQOz5Ay8I98590W3D5ghgsu3K0Eelzwhd67HHcovhuTNWlkys0DF2twA-vwMpdgm5PfRuuphKbUlov-qKrBxY7_dE_DYfc2uLsb9Qfjt-PBqN_hWy6CQbfXD1w4GPfGwe2wF-w7_Ffl2uuOhsH-HyeeaMc)

### Flujo detallado

| Paso | Acción |
|------|--------|
| 1 | Cierra stream autenticado en MediaServer |
| 2 | MediaServer limpia recursos (StreamedFile) |
| 3 | Detiene el reproductor (GstPlayer) |
| 4 | Track actual permanece en memoria (no se borra) |
| 5 | Siguiente play() reinicia desde el inicio |

### Estados posibles

```
PLAYING ──stop()──> STOPPED
PAUSED ──stop()──> STOPPED
STOPPED ──stop()──> STOPPED (sin efecto)
```

---

## 3. pause()

### Diagrama de secuencia

[![](https://mermaid.ink/img/pako:eNqFkuFu0zAQx1_Fuk8gpV1pm7W1UKQpqyIE2aJuIIHyxY2vnbXEDhcHMao-DM_Ci2En7VhFEf5gOXe__-V_p9tBYSQChwa_tqgLvFZiS6LKNXOnFmRVoWqhLUtjJhqWolQiNtqSKc8wq2dmhVoi8bdruoiyUjytRfF40JVIf0uTzEuTxnrYAz2SxoMoSlecUVdvWIu2wVev-2R_3xiLzHxDYp77hKQ2qhDMtcOwsb9-dhYIazKyLZQrY16qRWldhZ5kZ6jOxGrgXcSc9eaWRObQApYNsmUnRs2yD1ef390kJ8ooSjLO6k54av_UvKcylxasVjWWSuO_qNTNyzlEtm43m-Ms_UmywWFat-__RM_18TJ_Oj_Xi5DGWbn6eLe8Pttkl2GG3d3fZtmR-d-ctIQAtqQkcEstBlAhVcJ_ws4jOdgHrDAH7p5S0GMOud47jduOL8ZURxmZdvsAfCOcpwDaWgp73NnnaL8rsWm1BT4ddzWA7-A78MlsNhyHl5fzyXTxZjGdTwJ4Ah5Oh6NJ6MLhYrQIx7NRuA_gR_fX0XA-C_e_AQks-Ps?type=png)](https://mermaid.ai/live/edit#pako:eNqFkuFu0zAQx1_Fuk8gpV1pm7W1UKQpqyIE2aJuIIHyxY2vnbXEDhcHMao-DM_Ci2En7VhFEf5gOXe__-V_p9tBYSQChwa_tqgLvFZiS6LKNXOnFmRVoWqhLUtjJhqWolQiNtqSKc8wq2dmhVoi8bdruoiyUjytRfF40JVIf0uTzEuTxnrYAz2SxoMoSlecUVdvWIu2wVev-2R_3xiLzHxDYp77hKQ2qhDMtcOwsb9-dhYIazKyLZQrY16qRWldhZ5kZ6jOxGrgXcSc9eaWRObQApYNsmUnRs2yD1ef390kJ8ooSjLO6k54av_UvKcylxasVjWWSuO_qNTNyzlEtm43m-Ms_UmywWFat-__RM_18TJ_Oj_Xi5DGWbn6eLe8Pttkl2GG3d3fZtmR-d-ctIQAtqQkcEstBlAhVcJ_ws4jOdgHrDAH7p5S0GMOud47jduOL8ZURxmZdvsAfCOcpwDaWgp73NnnaL8rsWm1BT4ddzWA7-A78MlsNhyHl5fzyXTxZjGdTwJ4Ah5Oh6NJ6MLhYrQIx7NRuA_gR_fX0XA-C_e_AQks-Ps)

### Comportamiento

| Condición | Resultado |
|-----------|-----------|
| Player en PLAYING | Pausa exitosa → PAUSED |
| Player en PAUSED | Lanza PlayerError |
| Player en STOPPED | Lanza PlayerError |

### Estados posibles

```
PLAYING ──pause()──> PAUSED
PAUSED ──pause()──> PlayerError
STOPPED ──pause()──> PlayerError
```

---

## 4. get_status()

### Diagrama de secuencia

[![](https://mermaid.ink/img/pako:eNqNU-1u2jAUfRXLf2ilNGWF8GENpipUaNIoEWw_NkVCJr5NoyZ25jjTOsbD7Fn2YrPjpKGwoeVHdH11zrnn2vfucCQYYIIL-FoCj2CW0FjSLORIfzmVKomSnHKFFj6iBVoAS6gvuJIi_Qtm9YJZAWcgydutvJ4GKX3e0uip5qUgT6nzwFDnhTJgA7CQhX81nS5WBBWKqrJAEyQrYTcGtbG5i0sLtf97oQCJbyCRYS23KgEOCDSUCcQgRXmtX6mvtPo8IHXSTYqNiRIeX1y-s5B5cFU7ULKE6weaFnBYj6YKWcuIC1Pn9y9tMZeClZEuzYSFnVoz5kH3s_64DIK7mYWBVm_kzmodO2-uA5rbeO29E3y4_fz-ft5BP3V8-2l9N-u0uDYy3RxIocmkpbaofzdTY1to1dCJ4rGBM4IV9Ehvqafof8ivrrZic1bfcxOcGxol9cxuEoZopEqanoM-pDQ2TwVUHerqVzIP4BPUrMDajvGu2gtknTr1ISqlHm61aeo2eatbHfbYwbFMGCZmGh2cgcyoOeKdqRhi9QgZhJjokFH5FOKQG45esS9CZA1NijJ-xKQaZgeXOdMu6sV_ydo980XJFSb9QaWByQ5_x6Q3HLo33mAw6vXHb8b9Uc_Bz5h4fbfb83TaG3fH3s2w6-0d_KOq2nVHQ2__B6FGW1c?type=png)](https://mermaid.ai/live/edit#pako:eNqNU-1u2jAUfRXLf2ilNGWF8GENpipUaNIoEWw_NkVCJr5NoyZ25jjTOsbD7Fn2YrPjpKGwoeVHdH11zrnn2vfucCQYYIIL-FoCj2CW0FjSLORIfzmVKomSnHKFFj6iBVoAS6gvuJIi_Qtm9YJZAWcgydutvJ4GKX3e0uip5qUgT6nzwFDnhTJgA7CQhX81nS5WBBWKqrJAEyQrYTcGtbG5i0sLtf97oQCJbyCRYS23KgEOCDSUCcQgRXmtX6mvtPo8IHXSTYqNiRIeX1y-s5B5cFU7ULKE6weaFnBYj6YKWcuIC1Pn9y9tMZeClZEuzYSFnVoz5kH3s_64DIK7mYWBVm_kzmodO2-uA5rbeO29E3y4_fz-ft5BP3V8-2l9N-u0uDYy3RxIocmkpbaofzdTY1to1dCJ4rGBM4IV9Ehvqafof8ivrrZic1bfcxOcGxol9cxuEoZopEqanoM-pDQ2TwVUHerqVzIP4BPUrMDajvGu2gtknTr1ISqlHm61aeo2eatbHfbYwbFMGCZmGh2cgcyoOeKdqRhi9QgZhJjokFH5FOKQG45esS9CZA1NijJ-xKQaZgeXOdMu6sV_ydo980XJFSb9QaWByQ5_x6Q3HLo33mAw6vXHb8b9Uc_Bz5h4fbfb83TaG3fH3s2w6-0d_KOq2nVHQ2__B6FGW1c)

### Estructura de respuesta

```python
PlaybackStatus(
    state: PlaybackState,        # PLAYING, PAUSED, STOPPED
    current_track_id: str,       # ID de la pista actual
    repeat: bool                 # Flag de repetición
)
```

### Estados que reporta

| Estado | Significado |
|--------|------------|
| STOPPED | Player no está reproduciendo |
| PLAYING | Player reproduciendo activamente |
| PAUSED | Player pausado (se puede reanudar) |

---

## 5. next()

### Diagrama de secuencia

[![](https://mermaid.ink/img/pako:eNqFVNtu2kAQ_ZXRPoFEaMAkEKtBipworSoSBFEfKiQ02BPYxt6l6zXKRfmYfEAfqn4CP9ZZY24JFD9YtvfMmTNnj_dFhDoi4YuUfmWkQrqUODaYDBTwNUVjZSinqCx0AsAUOhRJDLSyRsc7ML0VpkcqIuN_HplP7W6MTyMMH4q6mMyO0v6qtE9mtgty3XWQ69Q6PgdYQDrBUbvd6flg8pZVRY-2VF6sLe4YW7jRMMEnmHJpLFMLIZoxRrgA5DS9I8cT-HD7DUqpVED3FFpdMFGcEnzZYFhX3mhLoFkyOBUBxmEWIzgZQ8mKHtfI9ZOTtEZA-xxiUqUld3kNXIINTQktUGrnb3AR3H39fnF5uw37qGWjwzkc53tRmmUUz4g5QSp2Vr_rlc-51ezyqr-_3wHXVqwqWn_Yetln4-3ISlIEqRxn_MBL1nCEhjLKx4gohvlvFcmQeCtzxyN9mLXDOcppeTQuKKjcvEZHWRjK-V-1i4XH5Cn7PozJDgsh6l6XcoOXwjZm7vSPilDeucWvjD0sLnCRBJXRDGHKKcB9wIvQZhjLZ1yF8X3Q3uHnf5CnRJgwVBuJ8b5IXnHXEa78YKs2Xf3I7PqXysCRoZ8UZhZzRzGzOpm_8Y-Lidu6bYaVl3pKaphaQ5gMU642VCrva3bd9aFXqKLdHuXJLQbgYwP_r7xPkCzDcBjdda0gzu8OXQx-MNObv0dxjqhIVMTYyEj41mRUEQmZBN2reHGQgbATSmggfH6M0DwMxEC9cg2fgT-0TpZlRmfjifDvkceuiGwaoV0e3quvixMx0Jmywq-d5hzCfxGPwvdqJ9WaV_e8lnfWOGsdNyviyWEa1WajVvOarfpZzTt5rYjnvOdxtVlv1RnunZ42GvVG8-T1H7364n4?type=png)](https://mermaid.ai/live/edit#pako:eNqFVNtu2kAQ_ZXRPoFEaMAkEKtBipworSoSBFEfKiQ02BPYxt6l6zXKRfmYfEAfqn4CP9ZZY24JFD9YtvfMmTNnj_dFhDoi4YuUfmWkQrqUODaYDBTwNUVjZSinqCx0AsAUOhRJDLSyRsc7ML0VpkcqIuN_HplP7W6MTyMMH4q6mMyO0v6qtE9mtgty3XWQ69Q6PgdYQDrBUbvd6flg8pZVRY-2VF6sLe4YW7jRMMEnmHJpLFMLIZoxRrgA5DS9I8cT-HD7DUqpVED3FFpdMFGcEnzZYFhX3mhLoFkyOBUBxmEWIzgZQ8mKHtfI9ZOTtEZA-xxiUqUld3kNXIINTQktUGrnb3AR3H39fnF5uw37qGWjwzkc53tRmmUUz4g5QSp2Vr_rlc-51ezyqr-_3wHXVqwqWn_Yetln4-3ISlIEqRxn_MBL1nCEhjLKx4gohvlvFcmQeCtzxyN9mLXDOcppeTQuKKjcvEZHWRjK-V-1i4XH5Cn7PozJDgsh6l6XcoOXwjZm7vSPilDeucWvjD0sLnCRBJXRDGHKKcB9wIvQZhjLZ1yF8X3Q3uHnf5CnRJgwVBuJ8b5IXnHXEa78YKs2Xf3I7PqXysCRoZ8UZhZzRzGzOpm_8Y-Lidu6bYaVl3pKaphaQ5gMU642VCrva3bd9aFXqKLdHuXJLQbgYwP_r7xPkCzDcBjdda0gzu8OXQx-MNObv0dxjqhIVMTYyEj41mRUEQmZBN2reHGQgbATSmggfH6M0DwMxEC9cg2fgT-0TpZlRmfjifDvkceuiGwaoV0e3quvixMx0Jmywq-d5hzCfxGPwvdqJ9WaV_e8lnfWOGsdNyviyWEa1WajVvOarfpZzTt5rYjnvOdxtVlv1RnunZ42GvVG8-T1H7364n4)

### Flujo

| Caso | Acción |
|------|--------|
| Sin playlist | No hace nada |
| Hay siguiente | Carga siguiente pista, mantiene estado |
| Fin de playlist + repeat ON | Vuelve al inicio |
| Fin de playlist + repeat OFF | No hace nada |

### Parámetro: keep_playing_state()

Este context manager preserve automáticamente el estado:
- Si estaba **PLAYING**: reproduce la nueva pista
- Si estaba **STOPPED**: mantiene parado

---

## 6. previous()

### Diagrama de secuencia

[![](https://mermaid.ink/img/pako:eNqFlN1u2kAQhV9ltFcgAcU2FFhFSBWtSFU5QdCrCilavAOsYu-663WUBPEwfYY-Ql6s4x9oaKDxBT_2OXO-nZ31jkVGIuMsw5856gg_K7GxIllqoCsV1qlIpUI7CCcgMghRKjEx2lkTn9HMj5o5aomWX63sh_EsFk8rEd3XvhjtGeviaF2gfTgnmc4KyTRzRb1CUEnCSXs8DuccbBnZSS0-KJNnjWb1vPoUsYNrlTljlYjBKdQIV-ADxpigdiarZMV1YxyCIQQoqt4Y2IonSMkrgDDQKmP_isN5u4ifcLj9Bo1MacA1Rs7U4RhnCNdv_IAatgeaS8m3qwrz1Fp2VGJ8zn-CRVQLDht0d85S8--UXpvGoTmHe7L5yrNo1538Xjz8SvpzpU8hQ-IqKZEgpanpaC9Sa2QeRerlt36_yqfI5SJWzwKi3NI-1szvy1MahZgaQauT-Fim0yaASGMViea54GIQvhDrShwhiV--WurbvCKl0QSRO5O8_KKBvKiezjjM67J4cWjKqaghaMLF_9MXCMmhy_-qifzC9h-nsh5ELVmLbaySjDubY4slaBNR_GW7QrJkbktHYck4_ZTC3i_ZUu_JQ2fvhzHJwWZNvtkyvha0hhbLUync4aVxvFudxInJtWPc75Y1GN-xR8YDr9_xAj8IhsGoNxp2By32xLj3sdcZ9DwvGAz9kRf09y32XGZ2OwN_6JPcD-ir63v9_R-KTHY2?type=png)](https://mermaid.ai/live/edit#pako:eNqFlN1u2kAQhV9ltFcgAcU2FFhFSBWtSFU5QdCrCilavAOsYu-663WUBPEwfYY-Ql6s4x9oaKDxBT_2OXO-nZ31jkVGIuMsw5856gg_K7GxIllqoCsV1qlIpUI7CCcgMghRKjEx2lkTn9HMj5o5aomWX63sh_EsFk8rEd3XvhjtGeviaF2gfTgnmc4KyTRzRb1CUEnCSXs8DuccbBnZSS0-KJNnjWb1vPoUsYNrlTljlYjBKdQIV-ADxpigdiarZMV1YxyCIQQoqt4Y2IonSMkrgDDQKmP_isN5u4ifcLj9Bo1MacA1Rs7U4RhnCNdv_IAatgeaS8m3qwrz1Fp2VGJ8zn-CRVQLDht0d85S8--UXpvGoTmHe7L5yrNo1538Xjz8SvpzpU8hQ-IqKZEgpanpaC9Sa2QeRerlt36_yqfI5SJWzwKi3NI-1szvy1MahZgaQauT-Fim0yaASGMViea54GIQvhDrShwhiV--WurbvCKl0QSRO5O8_KKBvKiezjjM67J4cWjKqaghaMLF_9MXCMmhy_-qifzC9h-nsh5ELVmLbaySjDubY4slaBNR_GW7QrJkbktHYck4_ZTC3i_ZUu_JQ2fvhzHJwWZNvtkyvha0hhbLUync4aVxvFudxInJtWPc75Y1GN-xR8YDr9_xAj8IhsGoNxp2By32xLj3sdcZ9DwvGAz9kRf09y32XGZ2OwN_6JPcD-ir63v9_R-KTHY2)

### Historial

El historial mantiene un **stack** de pistas reproducidas:

```
Secuencia de play():
  Track A → Track B → Track C

Historial:
  [A, B, C]  (C es el último/actual)

Llamar previous():
  pop() → [A, B]
  Reproduce B

Llamar previous() de nuevo:
  pop() → [A]
  Reproduce A

Llamar previous() nuevamente:
  < 2 elementos → sin efecto
```

### Reinicio del historial

El historial se reinicia si:
- Se cambia de MediaServer (unbind + bind)
- Se carga una nueva playlist

---

## 7. set_repeat()

### Diagrama de secuencia

[![](https://mermaid.ink/img/pako:eNp1kV1PgzAUhv9Kc640QTYok63RJQbvFDVcGhJzBmeMrLRYinEu--_ysU0vtBf9fN6nzekeMp0TCGjovSWV0X2JhcEqVaxrNRpbZmWNyrI4YtiwmPISI62s0fIPJjkzCamcjLhZmcnyReJuhdn2mJNkUjWG4-hquYwTwcyAuw3ZN0M1ob2wpqXJGmVDlyM79k_aEtMfZFgfu8tsi7L8QraWWLAxelQnR3VDcu2OJ-yW_Wj_tz7qguUkWYbVqtS_uU7aWyPBnh_AgcKUOYhe6UBFpsJ-CfueTcFuqKIURDfN0WxTSNWhy3SFetW6OsWMbosNiOFFDrR1jvb0B-fdsTiRbpUF4QeDA8QePkFwb-Z63Od8zhfBYj4NHdiB8K4DNww8j4dzf-Hx2cGBr-HOqRv6c7_Dfd4NU9-bHb4BewOhZA?type=png)](https://mermaid.ai/live/edit#pako:eNp1kV1PgzAUhv9Kc640QTYok63RJQbvFDVcGhJzBmeMrLRYinEu--_ysU0vtBf9fN6nzekeMp0TCGjovSWV0X2JhcEqVaxrNRpbZmWNyrI4YtiwmPISI62s0fIPJjkzCamcjLhZmcnyReJuhdn2mJNkUjWG4-hquYwTwcyAuw3ZN0M1ob2wpqXJGmVDlyM79k_aEtMfZFgfu8tsi7L8QraWWLAxelQnR3VDcu2OJ-yW_Wj_tz7qguUkWYbVqtS_uU7aWyPBnh_AgcKUOYhe6UBFpsJ-CfueTcFuqKIURDfN0WxTSNWhy3SFetW6OsWMbosNiOFFDrR1jvb0B-fdsTiRbpUF4QeDA8QePkFwb-Z63Od8zhfBYj4NHdiB8K4DNww8j4dzf-Hx2cGBr-HOqRv6c7_Dfd4NU9-bHb4BewOhZA)

### Comportamiento

| Llamada | Efecto |
|---------|--------|
| set_repeat(true) | Activa repetición |
| set_repeat(false) | Desactiva repetición |

### Interacción con next()

```
Estando en última pista de playlist:

Si repeat = true:
  next() → vuelve a primera pista

Si repeat = false:
  next() → sin efecto
```

### Aplicable a

- **Pista individual**: al terminar, se repite
- **Playlist**: al terminar última pista, vuelve a la primera

---

## Diagrama de Estados Global

```
                        ┌─────────────┐
                        │   STOPPED   │
                        └──────┬──────┘
                          ▲    │
                          │    │ play()
                pause()    │    ▼
                ┌──────────┼─────────────┐
                │          │             │
                │     ┌────┴────┐        │
                │     │ PLAYING │        │
                └────>│         │<───────┘
                      └────┬────┘     stop()
                           │
                           │ pause()
                           ▼
                        ┌──────────┐
                        │  PAUSED  │
                        └──────────┘
                             │
                             │ play()
                             ▼
                        ┌──────────┐
                        │ PLAYING  │ (reanuda)
                        └──────────┘

Estados internos durante reproducción:
  - get_status(): devuelve estado actual
  - next(): avanza pista (mantiene estado)
  - previous(): retrocede pista (mantiene estado)
  - set_repeat(): activa/desactiva repetición
```

---

## Resumen de Responsabilidades

### MediaRender (PlaybackController)
- Control de reproducción (play, pause, stop)
- Gestión de playlist (next, previous)
- Configuración de opciones (set_repeat)
- Consulta de estado (get_status)
- Mantenimiento de historial

### SecureStreamManager
- Apertura/cierre de streams autenticados
- Provisión de chunks de audio

### MediaServer
- Gestión de archivos de audio
- Lectura de chunks desde disco

### GstPlayer
- Reproducción real del audio
- Manejo de callbacks (get_chunk_hook, track_exhausted_hook)

---

## Casos de Uso Típicos

### Reproducción lineal
```
load_track(track1)
→ play()          # STOPPED → PLAYING
→ pause()         # PLAYING → PAUSED
→ play()          # PAUSED → PLAYING (reanuda)
→ stop()          # PLAYING → STOPPED
```

### Navegación en playlist
```
load_playlist(p1)        # Carga primera pista, parado
→ play()                 # Inicia reproducción
→ next()                 # Avanza a siguiente (sigue reproduciendo)
→ previous()             # Retrocede (sigue reproduciendo)
→ play() cuando termina  # track_exhausted_hook() llama next()
```

### Con repetición
```
load_playlist(p1)
→ set_repeat(true)
→ play()
→ [playlist se repite automáticamente al terminar]
```

### Consulta de estado
```
play()
→ get_status() → {PLAYING, track_id, repeat_flag}
→ pause()
→ get_status() → {PAUSED, track_id, repeat_flag}
```