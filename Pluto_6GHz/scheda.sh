# Eseguito da pluto.py via SSH, con sh -s. File ASCII.
set -eu
fail() { echo "Pluto: $*" >&2; exit 21; }
emit() { printf 'P6: %s\n' "$*"; }
ini=/etc/libiio.ini
devices=/sys/bus/iio/devices
tree=/proc/device-tree
usb=/sys/kernel/config/usb_gadget
read_ini() {
    if [ -r "$ini" ]; then
        sed -n "s/^[[:space:]]*$1[[:space:]]*=[[:space:]]*//p" "$ini" | head -n 1 | tr -d '\r'
    fi
}
read_tree() { tr -d '\000\r\n' < "$1"; }
read_env() {
    # Mai inviare l'intero ambiente U-Boot al computer.
    dump=$(fw_printenv 2>&1) || fail "fw_printenv non riuscito"
    case "$dump" in
      *"Bad CRC"*|*"bad CRC"*|*"Warning:"*|*"Cannot read"*|*"default environment"*) fail "ambiente U-Boot non affidabile";;
    esac
    printf '%s\n' "$dump" | grep -q '^bootcmd=' || fail "ambiente U-Boot incompleto o non standard" 
}
get_key() {
    if printf '%s\n' "$dump" | grep -q "^$1="; then
        printf '%s\n' "$dump" | sed -n "s/^$1=//p"
    else
        printf '@absent'
    fi
}
identify() {
    model=$(read_ini hw_model)
    if [ -z "$model" ] && [ -r "$tree/model" ]; then model=$(read_tree "$tree/model"); fi
    case "$model" in *PlutoSDR*|*PlutoSdr*|*plutosdr*) ;; *) fail "modello PlutoSDR non trovato";; esac
    serial=$(read_ini hw_serial)
    if [ -z "$serial" ]; then
        for sf in "$usb"/*/strings/0x409/serialnumber; do
            if [ -r "$sf" ]; then serial=$(cat "$sf"); break; fi
        done
    fi
    [ -n "$serial" ] || fail "seriale non disponibile"
    firmware=$(read_ini fw_version)
    if [ -z "$firmware" ] && [ -r /opt/VERSIONS ]; then
        firmware=$(grep device-fw /opt/VERSIONS | head -n 1)
    fi
    [ -n "$firmware" ] || fail "versione firmware non disponibile"
    phy=
    for d in "$devices"/iio:device*; do
        if [ -r "$d/name" ] && [ "$(cat "$d/name")" = ad9361-phy ]; then
            [ -z "$phy" ] || fail "piu dispositivi ad9361-phy"
            phy=$d
        fi
    done
    [ -n "$phy" ] || fail "ad9361-phy non trovato"
    lo=$phy/out_altvoltage0_RX_LO_frequency
    [ -r "$lo" ] || fail "RX LO non leggibile"
    active=
    for file in "$phy/of_node/compatible" "$phy/device/of_node/compatible"; do
        if [ -r "$file" ]; then
            active=$(tr '\000' '\n' < "$file" | head -n 1 | sed 's/^adi,//')
            break
        fi
    done
    if [ -z "$active" ] && [ -r "$ini" ]; then
        active=$(sed -n 's/^ad9361-phy,model=//p' "$ini" | head -n 1 | sed 's/^adi,//' | tr -d '\000\r')
    fi
    [ -n "$active" ] || fail "profilo attivo non leggibile"
    read_env
}
show_state() {
    identify
    emit "model=$model"
    emit "serial=$serial"
    emit "firmware=$firmware"
    emit "active=$active"
    emit "lo=$(cat "$lo")"
    for key in mode attr_name attr_val compatible; do emit "$key=$(get_key "$key")"; done
}
check_values() {
    [ "$(get_key attr_name)" = "$1" ] && [ "$(get_key attr_val)" = "$2" ] &&
      [ "$(get_key compatible)" = "$3" ] || fail "variabili diverse dalle attese"
}
expect_state() {
    identify
    [ "$serial" = "$1" ] && [ "$active" = "$2" ] &&
      [ "$(get_key mode)" = "$3" ] || fail "scheda o profilo cambiati"
    check_values "$4" "$5" "$6"
}
modify() {
    case "$1:$2" in
      attr_name:compatible|attr_name:@absent|attr_val:ad936[34]|attr_val:ad9363a|attr_val:@absent|compatible:ad936[34]|compatible:ad9363a|compatible:@absent) ;;
      *) fail "valore fuori elenco";;
    esac
    if [ "$2" = @absent ]; then
        fw_setenv "$1" || fail "errore cancellando $1"
    else
        fw_setenv "$1" "$2" || fail "errore scrivendo $1"
    fi
    read_env
    [ "$(get_key "$1")" = "$2" ] || fail "rilettura fallita per $1"
}
confirm_values() { read_env; check_values "$@"; emit saved; }
restore_lo() {
    trap - EXIT HUP INT TERM
    printf '%s\n' "$initial" > "$lo" || fail "ripristino RX LO fallito"
    after=$(cat "$lo")
    [ "$initial" = "$after" ] || fail "RX LO iniziale non confermato"
    emit "restored=$after"
}
test_lo() {
    initial=$(cat "$lo")
    case "$initial" in ''|*[!0-9]*) fail "RX LO iniziale non valido";; esac
    trap 'restore_lo' EXIT
    trap 'exit 22' HUP INT TERM
    for f in "$@"; do
        result=ERR
        if printf '%s\n' "$f" > "$lo"; then result=$(cat "$lo") || result=ERR; fi
        emit "$f $result"
    done
    restore_lo
}
