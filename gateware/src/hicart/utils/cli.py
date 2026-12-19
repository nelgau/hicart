from hicart.platform.dev_a import DevRevAPlatform

def main_runner(fragment, do_program=False):
    platform = DevRevAPlatform()
    platform.build(fragment, do_program=do_program)
    return fragment
